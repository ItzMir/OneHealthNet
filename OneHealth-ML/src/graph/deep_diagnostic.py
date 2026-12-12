#!/usr/bin/env python3
"""Deep diagnostic on the residual BUN/RIDEXMON anomalies.
Self-sufficient: trains a model and saves a checkpoint if one does not exist.
"""
import json, sys
from pathlib import Path
import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.graph.train_phase3 import (
    load_phase2, build_view_batch, forward_all_diseases,
    compute_loss, compute_pos_weights,
)
from src.graph.models import OneHealthRGCN


def ensure_model(artifacts, device, ckpt_path):
    """Return a trained model. Train + save if checkpoint missing."""
    disease_order_ids = artifacts["disease_order_ids"]
    schema_tensors = artifacts["schema_tensors"]
    model = OneHealthRGCN(schema_tensors, disease_order_ids,
                          feature_dim=3, hidden=128, num_layers=3, dropout=0.2).to(device)
    if ckpt_path.exists():
        print(f"Loading checkpoint: {ckpt_path.name}")
        ckpt = torch.load(ckpt_path, map_location=device, weights_only=False)
        model.load_state_dict(ckpt["model_state"])
        return model
    print("No checkpoint — training fresh model (30 epochs, ~3 min)...")
    tr = artifacts["train"]
    mask_plan = artifacts["mask_plan_by_d"]
    pos_weights = compute_pos_weights(tr["y"], tr["yp"])
    opt = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-4)
    train_idx = artifacts["train_indices"][:2000]
    for epoch in range(30):
        model.train()
        perm = np.random.permutation(train_idx)
        for i in range(0, len(perm), 32):
            b = perm[i:i+32]
            Xb = tr["X"][b].to(device)
            Mb = tr["M"][b].to(device)
            yb = tr["y"][b].to(device)
            ypb = tr["yp"][b].to(device)
            logits = forward_all_diseases(model, Xb, Mb, mask_plan,
                                          disease_order_ids, schema_tensors, device)
            loss = compute_loss(logits, yb, ypb, pos_weights)
            opt.zero_grad(); loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
        if (epoch + 1) % 10 == 0:
            print(f"  epoch {epoch+1}/30 loss={loss.item():.4f}")
    ckpt_path.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"model_state": model.state_dict()}, ckpt_path)
    print(f"  saved checkpoint: {ckpt_path.relative_to(ROOT)}")
    return model


def main():
    device = torch.device("cpu")
    artifacts = load_phase2()
    disease_order_ids = artifacts["disease_order_ids"]
    schema_tensors = artifacts["schema_tensors"]
    mask_plan = artifacts["mask_plan_by_d"]
    tr = artifacts["train"]
    with open(ROOT / "data/graph/phase2/preprocessing_stats.json") as f:
        features = json.load(f)["features"]
    with open(ROOT / "data/graph/phase2/schema/node_index.json") as f:
        node_index = json.load(f)

    ckpt = ROOT / "data/graph/phase3_runs/rgcn_smoke/best_model.pt"
    model = ensure_model(artifacts, device, ckpt)
    model.eval()

    B = 4
    X = tr["X"][:B].clone()
    M = torch.zeros(B, 104, dtype=torch.bool)
    diabetes_mask = list(mask_plan["D_DIABETES"])
    x_feat, edge_idx = build_view_batch(X, M, diabetes_mask, schema_tensors, device)

    # ---- DIAG 1: Determinism ----
    print("\n" + "=" * 76)
    print("DIAG 1 - Determinism (same input, 2 forward passes)")
    print("=" * 76)
    with torch.no_grad():
        l1 = model(x_feat, edge_idx, B)
        l2 = model(x_feat, edge_idx, B)
    d = (l1 - l2).abs().max().item()
    print(f"  max diff = {d:.10e}  [{'DETERMINISTIC' if d < 1e-6 else 'NONDETERMINISTIC'}]")

    # ---- DIAG 2: Readout pool sources ----
    print("\n" + "=" * 76)
    print("DIAG 2 - Readout pool source names")
    print("=" * 76)
    for d_id in ["D_DIABETES", "D_HYPERTENSION", "D_CKD"]:
        print(f"\n{d_id}:")
        for (src_t, rel), positions in model.disease_neighbors[d_id].items():
            ei = schema_tensors[(src_t, rel, "disease")]
            inv = {v: k for k, v in node_index[src_t].items()}
            sources = [inv[ei[0, k].item()] for k in positions]
            print(f"  {src_t}.{rel} ({len(sources)}): {sources}")

    # ---- DIAG 3: BFS from C_BUN ----
    print("\n" + "=" * 76)
    print("DIAG 3 - BFS from C_BUN over graph")
    print("=" * 76)
    process_inv = {v: k for k, v in node_index["process"].items()}
    disease_inv = {v: k for k, v in node_index["disease"].items()}
    bun_c = node_index["concept"]["C_BUN"]
    ctp = schema_tensors[("concept", "measures", "process")]
    bun_edges = (ctp[0] == bun_c).nonzero(as_tuple=True)[0]
    processes = set()
    for k in bun_edges:
        p = ctp[1, k].item()
        processes.add(p)
        print(f"  C_BUN -> {process_inv.get(p, p)}")
    ptd = schema_tensors[("process", "contributes_to", "disease")]
    diseases = set()
    for p in processes:
        for k in (ptd[0] == p).nonzero(as_tuple=True)[0]:
            d_idx = ptd[1, k].item()
            diseases.add(d_idx)
            print(f"  {process_inv.get(p, p)} -> {disease_inv.get(d_idx, d_idx)}")
    print(f"\n  BUN can reach: {[disease_inv.get(i) for i in sorted(diseases)]}")

    # ---- DIAG 4: Edge integrity ----
    print("\n" + "=" * 76)
    print("DIAG 4 - Verify schema edge files match disease_order")
    print("=" * 76)
    ptd_all = schema_tensors[("process", "contributes_to", "disease")]
    for d_idx, d_id in enumerate(disease_order_ids):
        expected = node_index["disease"][d_id]
        count = (ptd_all[1] == d_idx).sum().item()
        status = "[OK]" if d_idx == expected else "[MISMATCH]"
        print(f"  {d_id:24s}  label={d_idx}  node={expected}  "
              f"ptd_edges_to_idx_{d_idx}={count:2d}  {status}")


if __name__ == "__main__":
    main()