#!/usr/bin/env python3
"""
Phase 3 diagnostic — overfit test.

Two probes on 200 training patients, 40 epochs each:
  A) masking OFF — verifies pipeline can overfit (AUROC should hit ≥0.85 on
     diseases whose diagnostic features are visible)
  B) masking ON — verifies per-disease masking removes diagnostic signal
     (AUROC should drop meaningfully)
"""
import sys
import time
from pathlib import Path

import numpy as np
import torch
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.graph.train_phase3 import (
    load_phase2, forward_all_diseases, compute_loss, compute_pos_weights,
)
from src.graph.models import OneHealthRGCN


def probe(artifacts, mask_plan_by_d, n_samples=200, epochs=40,
          batch_size=16, lr=1e-3, seed=42):
    torch.manual_seed(seed)
    np.random.seed(seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    tr = artifacts["train"]
    disease_order_ids = artifacts["disease_order_ids"]
    schema_tensors = artifacts["schema_tensors"]
    idxs = artifacts["train_indices"][:n_samples]

    X = tr["X"][idxs]
    M = tr["M"][idxs]
    y = tr["y"][idxs]
    yp = tr["yp"][idxs]

    model = OneHealthRGCN(
        schema_tensors, disease_order_ids,
        feature_dim=3, hidden=128, num_layers=3, dropout=0.2,
    ).to(device)
    pos_weights = compute_pos_weights(y, yp)
    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)

    t0 = time.time()
    final_loss = 0.0
    n_seen = 0
    for epoch in range(epochs):
        model.train()
        perm = np.random.permutation(len(X))
        total_loss = 0.0
        n_seen = 0
        for i in range(0, len(perm), batch_size):
            batch = perm[i:i + batch_size]
            Xb = X[batch].to(device)
            Mb = M[batch].to(device)
            yb = y[batch].to(device)
            ypb = yp[batch].to(device)

            logits = forward_all_diseases(
                model, Xb, Mb, mask_plan_by_d, disease_order_ids,
                schema_tensors, device,
            )
            loss = compute_loss(logits, yb, ypb, pos_weights)
            optimizer.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            total_loss += loss.item() * len(batch)
            n_seen += len(batch)
        final_loss = total_loss / max(n_seen, 1)

    # Evaluate on the SAME subset (overfit test)
    model.eval()
    with torch.no_grad():
        all_logits = []
        for i in range(0, len(X), 64):
            Xb = X[i:i + 64].to(device)
            Mb = M[i:i + 64].to(device)
            all_logits.append(
                forward_all_diseases(model, Xb, Mb, mask_plan_by_d,
                                     disease_order_ids, schema_tensors, device).cpu()
            )
        all_logits = torch.cat(all_logits, dim=0)

    per_disease = {}
    for d_idx, d_id in enumerate(disease_order_ids):
        mask = yp[:, d_idx]
        if mask.sum() < 4:
            per_disease[d_id] = float("nan")
            continue
        y_d = y[mask, d_idx].numpy()
        p_d = torch.sigmoid(all_logits[mask, d_idx]).numpy()
        if len(np.unique(y_d)) < 2:
            per_disease[d_id] = float("nan")
            continue
        per_disease[d_id] = float(roc_auc_score(y_d, p_d))

    return per_disease, final_loss, time.time() - t0


def main():
    print("Loading Phase 2 artifacts ...")
    artifacts = load_phase2()
    print(f"  disease order: {artifacts['disease_order_ids']}\n")

    print("Probe A: masking OFF (diagnostic features fully visible)")
    print("  Training 40 epochs on 200 patients...")
    auroc_off, loss_off, t_off = probe(artifacts, mask_plan_by_d={}, epochs=40)
    print(f"  done in {t_off:.1f}s, final loss = {loss_off:.4f}\n")

    print("Probe B: masking ON (real configuration)")
    print("  Training 40 epochs on 200 patients...")
    auroc_on, loss_on, t_on = probe(
        artifacts, mask_plan_by_d=artifacts["mask_plan_by_d"], epochs=40
    )
    print(f"  done in {t_on:.1f}s, final loss = {loss_on:.4f}\n")

    print("=" * 72)
    print("OVERFIT DIAGNOSTIC - train AUROC on 200-patient subset (40 epochs)")
    print("=" * 72)
    print(f"{'disease':24s}  {'no_mask':>10s}  {'mask_on':>10s}  {'drop':>8s}")
    for d_id in artifacts["disease_order_ids"]:
        a = auroc_off.get(d_id, float("nan"))
        b = auroc_on.get(d_id, float("nan"))
        drop = a - b if not (np.isnan(a) or np.isnan(b)) else float("nan")
        a_s = f"{a:.4f}" if not np.isnan(a) else "  nan"
        b_s = f"{b:.4f}" if not np.isnan(b) else "  nan"
        d_s = f"{drop:+.4f}" if not np.isnan(drop) else "  nan"
        print(f"{d_id:24s}  {a_s:>10s}  {b_s:>10s}  {d_s:>8s}")

    print()
    print("=" * 72)
    print("VERDICT")
    print("=" * 72)

    overfit_ok = (
        auroc_off.get("D_DIABETES", 0) > 0.85
        or auroc_off.get("D_HYPERTENSION", 0) > 0.85
        or auroc_off.get("D_CKD", 0) > 0.85
    )
    print(f"  [{'PASS' if overfit_ok else 'FAIL'}]  no-mask overfit: pipeline can learn")
    print(f"        (diabetes no-mask AUROC = "
          f"{auroc_off.get('D_DIABETES', float('nan')):.3f}, target >0.85)")

    diabetes_drop = auroc_off.get("D_DIABETES", 0) - auroc_on.get("D_DIABETES", 0)
    masking_ok = diabetes_drop > 0.10
    print(f"  [{'PASS' if masking_ok else 'FAIL'}]  masking drops diabetes AUROC")
    print(f"        (drop = {diabetes_drop:+.3f}, target >0.10)")

    if overfit_ok and masking_ok:
        print("\n[OK] Pipeline validated. Ready for full Kaggle training.")
        return 0
    elif overfit_ok:
        print("\n[WARN] Pipeline works but masking may be leaking. Debug masking.")
        return 1
    else:
        print("\n[FAIL] Pipeline cannot fit 200 patients. Needs debugging.")
        return 2


if __name__ == "__main__":
    sys.exit(main())