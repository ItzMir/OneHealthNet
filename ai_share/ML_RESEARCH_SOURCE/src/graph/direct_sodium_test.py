#!/usr/bin/env python3
"""Direct leakage test: does tampering a leakage feature change the
prediction for a disease it should NOT affect?"""
import json
import sys
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.graph.train_phase3 import load_phase2, build_view_batch, compute_pos_weights
from src.graph.models import OneHealthRGCN


def train_fresh_model(artifacts, device, epochs=30, n_train=2000):
    from src.graph.train_phase3 import forward_all_diseases, compute_loss
    tr = artifacts["train"]
    disease_order_ids = artifacts["disease_order_ids"]
    mask_plan = artifacts["mask_plan_by_d"]
    schema_tensors = artifacts["schema_tensors"]
    model = OneHealthRGCN(schema_tensors, disease_order_ids,
                          feature_dim=3, hidden=128, num_layers=3, dropout=0.2).to(device)
    pos_weights = compute_pos_weights(tr["y"], tr["yp"])
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-4)
    train_idx = artifacts["train_indices"][:n_train]
    for _ in range(epochs):
        model.train()
        perm = np.random.permutation(train_idx)
        for i in range(0, len(perm), 32):
            batch = perm[i:i+32]
            Xb = tr["X"][batch].to(device)
            Mb = tr["M"][batch].to(device)
            yb = tr["y"][batch].to(device)
            ypb = tr["yp"][batch].to(device)
            logits = forward_all_diseases(model, Xb, Mb, mask_plan,
                                           disease_order_ids, schema_tensors, device)
            loss = compute_loss(logits, yb, ypb, pos_weights)
            optimizer.zero_grad(); loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
    return model


def main():
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    artifacts = load_phase2()
    tr = artifacts["train"]
    disease_order_ids = artifacts["disease_order_ids"]
    mask_plan = artifacts["mask_plan_by_d"]
    schema_tensors = artifacts["schema_tensors"]

    with open(ROOT / "data" / "graph" / "phase2" / "preprocessing_stats.json") as f:
        features = json.load(f)["features"]

    # Look up indices by NAME, not by hardcoded number
    def idx_of(name):
        return features.index(name)

    print("Feature index lookup (verified by name):")
    for name in ["LBXSBU", "LBXSLDSI", "LBXSNASI", "LBXSOSSI", "LBXSCR", "LBXTC", "RIDEXMON"]:
        print(f"  {name:10s} -> index {idx_of(name):3d}")
    print()

    # Check for existing fresh checkpoint
    ckpt_path = ROOT / "data" / "graph" / "phase3_runs" / "rgcn_smoke" / "best_model.pt"
    if ckpt_path.exists():
        print(f"Using existing checkpoint: {ckpt_path.relative_to(ROOT)}")
        model = OneHealthRGCN(schema_tensors, disease_order_ids,
                              feature_dim=3, hidden=128, num_layers=3, dropout=0.2).to(device)
        ckpt = torch.load(ckpt_path, map_location=device, weights_only=False)
        model.load_state_dict(ckpt["model_state"])
    else:
        print("Training fresh model (30 epochs on 2000 patients, ~3 min)...")
        model = train_fresh_model(artifacts, device)
    model.eval()

    # ----------------------------------------------------------------
    # TEST 1: logit invariance to leakage features for diabetes
    # ----------------------------------------------------------------
    print("\n" + "=" * 76)
    print("TEST 1 - Direct logit diff: does tampering sodium/BUN/osmolality")
    print("         change the DIABETES prediction?")
    print("=" * 76)

    B = 64
    X_test = tr["X"][:B].clone()
    M_test = torch.zeros(B, 104, dtype=torch.bool, device=device)
    diabetes_d_idx = disease_order_ids.index("D_DIABETES")
    hypertension_d_idx = disease_order_ids.index("D_HYPERTENSION")
    diabetes_mask = list(mask_plan["D_DIABETES"])

    x_feat, edge_idx = build_view_batch(X_test, M_test, diabetes_mask,
                                         schema_tensors, device)
    with torch.no_grad():
        base_logits = model(x_feat, edge_idx, B)
    base_diabetes = base_logits[:, diabetes_d_idx]
    base_hypertension = base_logits[:, hypertension_d_idx]

    print(f"\nDiabetes readout uses {len(diabetes_mask)} masked features: "
          f"{[features[i] for i in diabetes_mask]}")
    print()

    leak_features = ["LBXSOSSI", "LBXSNASI", "LBXSBU"]
    tamper_results = {}
    for name in leak_features:
        idx = idx_of(name)
        X_tampered = X_test.clone()
        X_tampered[:, idx] = 10.0
        x_ft, e_it = build_view_batch(X_tampered, M_test, diabetes_mask,
                                       schema_tensors, device)
        with torch.no_grad():
            tamp_logits = model(x_ft, e_it, B)
        diff_diabetes = (tamp_logits[:, diabetes_d_idx] - base_diabetes).abs().max().item()
        diff_hypertension = (tamp_logits[:, hypertension_d_idx] - base_hypertension).abs().max().item()
        tamper_results[name] = {"diabetes_diff": diff_diabetes, "hypertension_diff": diff_hypertension}
        print(f"  {name} (idx {idx}) = +10 std")
        print(f"    Diabetes logit diff:     {diff_diabetes:.10e}  "
              f"({'no effect' if diff_diabetes < 1e-5 else 'EFFECT'})")
        print(f"    Hypertension logit diff: {diff_hypertension:.10e}  "
              f"({'no effect' if diff_hypertension < 1e-5 else 'effect'})")
        print()

    # ----------------------------------------------------------------
    # TEST 2: RIDEXMON control (provably dead-end in graph)
    # ----------------------------------------------------------------
    print("=" * 76)
    print("TEST 2 - RIDEXMON control (dead-end confounder)")
    print("=" * 76)
    rid_idx = idx_of("RIDEXMON")
    X_rid = X_test.clone()
    X_rid[:, rid_idx] = 10.0
    x_ft, e_it = build_view_batch(X_rid, M_test, diabetes_mask,
                                    schema_tensors, device)
    with torch.no_grad():
        rid_logits = model(x_ft, e_it, B)

    rid_results = {}
    for d_idx, d_id in enumerate(disease_order_ids):
        diff = (rid_logits[:, d_idx] - base_logits[:, d_idx]).abs().max().item()
        rid_results[d_id] = diff
        print(f"  RIDEXMON -> {d_id:24s}  diff={diff:.10e}  "
              f"({'OK' if diff < 1e-5 else 'UNEXPECTED'})")

    # ----------------------------------------------------------------
    # VERDICT
    # ----------------------------------------------------------------
    print("\n" + "=" * 76)
    print("VERDICT")
    print("=" * 76)

    sodium_diff = tamper_results["LBXSNASI"]["diabetes_diff"]
    osmolality_diff = tamper_results["LBXSOSSI"]["diabetes_diff"]
    bun_diff = tamper_results["LBXSBU"]["diabetes_diff"]
    max_leak_effect = max(sodium_diff, osmolality_diff, bun_diff)

    # RIDEXMON control tells us the baseline noise floor
    rid_max = max(rid_results.values())
    print(f"  RIDEXMON control max diff (should be ~0): {rid_max:.10e}")
    print(f"  Sodium/osmolality/BUN max diff to diabetes: {max_leak_effect:.10e}")
    print()

    if max_leak_effect < 1e-5:
        print("  [PASS]  Leakage features have ZERO effect on diabetes logits.")
        print("          The 0.022 'drop' in verify_masking TEST 2 is AUROC-tie")
        print("          noise from the partially-trained model, not leakage.")
        print("          Graph topology is correct. Pipeline validated.")
        return 0
    else:
        print(f"  [FAIL]  Leakage features DO affect diabetes predictions.")
        print(f"          Sodium diff:      {sodium_diff:.10e}")
        print(f"          Osmolality diff:  {osmolality_diff:.10e}")
        print(f"          BUN diff:         {bun_diff:.10e}")
        print(f"\n          This is a real graph path leak. Investigate the")
        print(f"          concept-to-process and process-to-disease edges.")
        return 1


if __name__ == "__main__":
    sys.exit(main())