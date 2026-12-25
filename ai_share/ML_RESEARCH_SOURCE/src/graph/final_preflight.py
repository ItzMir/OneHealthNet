#!/usr/bin/env python3
"""CONSOLIDATED Phase 3 pre-flight. ONE training run, full validation."""
import json, sys, time
from pathlib import Path
import numpy as np
import torch
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.graph.train_phase3 import (
    load_phase2, build_view_batch, forward_all_diseases,
    compute_loss, compute_pos_weights,
)
from src.graph.models import OneHealthRGCN


def train_model(artifacts, device, n_train=2000, epochs=30, batch_size=32):
    tr = artifacts["train"]
    disease_order_ids = artifacts["disease_order_ids"]
    mask_plan = artifacts["mask_plan_by_d"]
    schema_tensors = artifacts["schema_tensors"]
    model = OneHealthRGCN(schema_tensors, disease_order_ids,
                          feature_dim=3, hidden=128, num_layers=3, dropout=0.2).to(device)
    pos_weights = compute_pos_weights(tr["y"], tr["yp"])
    opt = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-4)
    train_idx = artifacts["train_indices"][:n_train]
    t0 = time.time()
    for epoch in range(epochs):
        model.train()
        perm = np.random.permutation(train_idx)
        for i in range(0, len(perm), batch_size):
            b = perm[i:i+batch_size]
            Xb = tr["X"][b].to(device); Mb = tr["M"][b].to(device)
            yb = tr["y"][b].to(device); ypb = tr["yp"][b].to(device)
            logits = forward_all_diseases(model, Xb, Mb, mask_plan,
                                          disease_order_ids, schema_tensors, device)
            loss = compute_loss(logits, yb, ypb, pos_weights)
            opt.zero_grad(); loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
        if (epoch+1) % 5 == 0:
            print(f"  epoch {epoch+1:2d}/{epochs}  loss={loss.item():.4f}  [{time.time()-t0:.0f}s]")
    return model


def test_invariance(model, X, mask_plan, disease_order_ids, schema_tensors, device, n=32):
    model.eval()
    B = min(n, len(X))
    X_test = X[:B].clone()
    M = torch.zeros(B, 104, dtype=torch.bool, device=device)
    total = passed = 0; failures = []
    for d_idx, d_id in enumerate(disease_order_ids):
        mask_idx = list(mask_plan.get(d_id, []))
        x_feat, e_idx = build_view_batch(X_test, M, mask_idx, schema_tensors, device)
        with torch.no_grad():
            base = model(x_feat, e_idx, B)[:, d_idx]
        for f_idx in mask_idx:
            X_tamp = X_test.clone(); X_tamp[:, f_idx] = 10.0
            x_ft, e_it = build_view_batch(X_tamp, M, mask_idx, schema_tensors, device)
            with torch.no_grad():
                tamp = model(x_ft, e_it, B)[:, d_idx]
            diff = (tamp - base).abs().max().item()
            total += 1
            if diff < 1e-5: passed += 1
            else: failures.append((d_id, f_idx, diff))
    return passed, total, failures


def test_controls(model, X, features, disease_order_ids, schema_tensors, device, n=32):
    model.eval()
    B = min(n, len(X))
    X_test = X[:B].clone()
    M = torch.zeros(B, 104, dtype=torch.bool, device=device)
    x_feat, e_idx = build_view_batch(X_test, M, [], schema_tensors, device)
    with torch.no_grad():
        base = model(x_feat, e_idx, B)
    results = []
    for feat, forbidden in [
        ("RIDEXMON", {"D_DIABETES", "D_HYPERTENSION", "D_CKD", "D_DYSLIPIDEMIA",
                      "D_CVD", "D_METABOLIC_SYNDROME", "D_LIVER_DISEASE"}),
        ("LBXSNASI", {"D_DIABETES", "D_METABOLIC_SYNDROME"}),
        ("LBXSOSSI", {"D_DIABETES", "D_METABOLIC_SYNDROME"}),
        ("LBXSBU",   {"D_DIABETES", "D_METABOLIC_SYNDROME"}),
    ]:
        idx = features.index(feat)
        X_tamp = X_test.clone(); X_tamp[:, idx] = 10.0
        x_ft, e_it = build_view_batch(X_tamp, M, [], schema_tensors, device)
        with torch.no_grad():
            tamp = model(x_ft, e_it, B)
        for d_id in forbidden:
            d_idx = disease_order_ids.index(d_id)
            diff = (tamp[:, d_idx] - base[:, d_idx]).abs().max().item()
            results.append((feat, d_id, diff))
    return results


@torch.no_grad()
def compute_auroc(model, X, y, yp, mask_plan, disease_order_ids,
                   schema_tensors, device, batch_size=64):
    model.eval()
    N = len(X); all_logits = []
    for i in range(0, N, batch_size):
        Xb = X[i:i+batch_size].to(device)
        Mb = torch.zeros(Xb.size(0), 104, dtype=torch.bool, device=device)
        logits = forward_all_diseases(model, Xb, Mb, mask_plan,
                                       disease_order_ids, schema_tensors, device)
        all_logits.append(logits.cpu())
    all_logits = torch.cat(all_logits, dim=0)
    metrics = {}
    for d_idx, d_id in enumerate(disease_order_ids):
        m = yp[:, d_idx]
        if m.sum() < 4: metrics[d_id] = float("nan"); continue
        y_d = y[m, d_idx].numpy()
        p_d = torch.sigmoid(all_logits[m, d_idx]).numpy()
        if len(np.unique(y_d)) < 2: metrics[d_id] = float("nan"); continue
        metrics[d_id] = roc_auc_score(y_d, p_d)
    return metrics


def main():
    torch.manual_seed(42); np.random.seed(42)
    device = torch.device("cpu")
    print("=" * 78)
    print("CONSOLIDATED PHASE 3 PRE-FLIGHT (one training run, ~3 min)")
    print("=" * 78)

    artifacts = load_phase2()
    tr = artifacts["train"]
    disease_order_ids = artifacts["disease_order_ids"]
    mask_plan = artifacts["mask_plan_by_d"]
    schema_tensors = artifacts["schema_tensors"]
    with open(ROOT / "data/graph/phase2/preprocessing_stats.json") as f:
        features = json.load(f)["features"]

    ckpt_path = ROOT / "data/graph/phase3_runs/preflight/model.pt"
    ckpt_path.parent.mkdir(parents=True, exist_ok=True)
    if ckpt_path.exists():
        print(f"\nLoading existing checkpoint: {ckpt_path.relative_to(ROOT)}")
        model = OneHealthRGCN(schema_tensors, disease_order_ids,
                              feature_dim=3, hidden=128, num_layers=3, dropout=0.2).to(device)
        model.load_state_dict(torch.load(ckpt_path, map_location=device,
                                          weights_only=False)["model_state"])
    else:
        print(f"\nTraining fresh model (30 epochs, 2000 patients)...")
        model = train_model(artifacts, device)
        torch.save({"model_state": model.state_dict()}, ckpt_path)
        print(f"  saved: {ckpt_path.relative_to(ROOT)}")

    print("\n" + "=" * 78)
    print("TEST 1 — Masking invariance (architectural, no learning required)")
    print("=" * 78)
    p, t, fails = test_invariance(model, tr["X"], mask_plan, disease_order_ids,
                                    schema_tensors, device)
    print(f"  {p}/{t} invariance checks passed")
    for d_id, f_idx, diff in fails[:5]:
        print(f"    FAIL: {d_id} mask feature {f_idx} (diff={diff:.3e})")
    test1 = (p == t)

    print("\n" + "=" * 78)
    print("TEST 2 — Control features (RIDEXMON + leakage features on wrong diseases)")
    print("=" * 78)
    ctrl = test_controls(model, tr["X"], features, disease_order_ids,
                          schema_tensors, device)
    test2 = True
    for feat, d_id, diff in ctrl:
        status = "[OK]  " if diff < 1e-5 else "[FAIL]"
        if diff >= 1e-5: test2 = False
        print(f"  {status} {feat:10s} -> {d_id:24s}  diff={diff:.3e}")

    print("\n" + "=" * 78)
    print("TEST 3 — Model learned (train AUROC on the 2000 subset)")
    print("=" * 78)
    auroc = compute_auroc(model, tr["X"][:2000], tr["y"][:2000], tr["yp"][:2000],
                          mask_plan, disease_order_ids, schema_tensors, device)
    threshold = 0.70
    test3 = True
    for d_id in disease_order_ids:
        v = auroc[d_id]
        if np.isnan(v):
            print(f"  [SKIP] {d_id:24s}  (insufficient data)")
            continue
        status = "[OK]  " if v >= threshold else "[WARN]"
        if v < threshold: test3 = False
        print(f"  {status} {d_id:24s}  train_AUROC={v:.4f}")

    print("\n" + "=" * 78)
    print("FINAL VERDICT")
    print("=" * 78)
    print(f"  Test 1 (invariance):     {'PASS' if test1 else 'FAIL'}")
    print(f"  Test 2 (control feats):  {'PASS' if test2 else 'FAIL'}")
    print(f"  Test 3 (learning):       {'PASS' if test3 else 'FAIL'}")
    print()
    if test1 and test2 and test3:
        print("  [PASS] — Pipeline validated end-to-end. Ready for Kaggle.")
        return 0
    print("  [FAIL] — At least one test failed. Do not proceed.")
    return 1


if __name__ == "__main__":
    sys.exit(main())