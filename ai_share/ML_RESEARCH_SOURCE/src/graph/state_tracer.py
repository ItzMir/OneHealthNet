#!/usr/bin/env python3
"""Trace h_dict states when BUN is tampered. Answers:
- Does BP_RENAL_FILTRATION's state change when BUN is tampered?
- Does each disease's readout pool change? by how much?
- Does the final logit change? by how much?
"""
import json, sys
from pathlib import Path
import numpy as np
import torch
import torch.nn.functional as F

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.graph.train_phase3 import load_phase2, build_view_batch
from src.graph.models import OneHealthRGCN

NODE_TYPES = ["feature", "concept", "process", "disease"]


def compute_states(model, x_feature, edge_index_dict, B, device):
    """Replicate forward up to h_dict, without readout."""
    h_dict = {
        "feature": model._tokenize_features(x_feature, B),
        "concept": model.concept_emb(torch.arange(98, device=device).repeat(B)),
        "process": model.process_emb(torch.arange(30, device=device).repeat(B)),
        "disease": model.disease_emb(torch.arange(7, device=device).repeat(B)),
    }
    for conv, norm_dict in zip(model.convs, model.norms):
        h_new = conv(h_dict, edge_index_dict)
        h_dict = {t: norm_dict[t](h_dict[t] + h_new.get(t, torch.zeros_like(h_dict[t])))
                  for t in NODE_TYPES}
        h_dict = {t: F.dropout(F.relu(v), p=model.dropout, training=False)
                  for t, v in h_dict.items()}
    return h_dict


def compute_pool(model, h_dict, edge_index_dict, d_idx, B, device):
    """Replicate readout pool for a disease d."""
    d_id = model.disease_order_ids[d_idx]
    groups = []
    for (src_t, rel), positions in model.disease_neighbors[d_id].items():
        K = len(positions)
        k_arr = torch.tensor(positions, dtype=torch.long, device=device)
        E_local = model.disease_E_local[(src_t, rel)]
        edge_positions = (
            torch.arange(B, device=device).unsqueeze(1) * E_local + k_arr.unsqueeze(0)
        ).reshape(-1)
        src_nodes = edge_index_dict[(src_t, rel, "disease")][0][edge_positions]
        h_src = h_dict[src_t][src_nodes].view(B, K, model.hidden)
        groups.append((f"{src_t}.{rel}", h_src, positions))
    return groups


def main():
    device = torch.device("cpu")
    artifacts = load_phase2()
    tr = artifacts["train"]
    disease_order_ids = artifacts["disease_order_ids"]
    mask_plan = artifacts["mask_plan_by_d"]
    schema_tensors = artifacts["schema_tensors"]

    with open(ROOT / "data/graph/phase2/preprocessing_stats.json") as f:
        features = json.load(f)["features"]
    with open(ROOT / "data/graph/phase2/schema/node_index.json") as f:
        node_index = json.load(f)
    process_inv = {v: k for k, v in node_index["process"].items()}

    ckpt = ROOT / "data/graph/phase3_runs/rgcn_smoke/best_model.pt"
    if not ckpt.exists():
        print(f"FATAL: checkpoint not found at {ckpt}")
        print("Run deep_diagnostic.py first to train and save one.")
        sys.exit(1)

    model = OneHealthRGCN(schema_tensors, disease_order_ids,
                          feature_dim=3, hidden=128, num_layers=3, dropout=0.2).to(device)
    model.load_state_dict(torch.load(ckpt, map_location=device, weights_only=False)["model_state"])
    model.eval()

    B = 8
    X = tr["X"][:B].clone()
    M = torch.zeros(B, 104, dtype=torch.bool)
    diabetes_mask = list(mask_plan["D_DIABETES"])

    x_feat_base, e_idx = build_view_batch(X, M, diabetes_mask, schema_tensors, device)
    with torch.no_grad():
        h_base = compute_states(model, x_feat_base, e_idx, B, device)
        logits_base = model(x_feat_base, e_idx, B)

    X_tamp = X.clone()
    bun_idx = features.index("LBXSBU")
    X_tamp[:, bun_idx] = 10.0
    x_feat_tamp, _ = build_view_batch(X_tamp, M, diabetes_mask, schema_tensors, device)
    with torch.no_grad():
        h_tamp = compute_states(model, x_feat_tamp, e_idx, B, device)
        logits_tamp = model(x_feat_tamp, e_idx, B)

    print("=" * 76)
    print(f"BUN tamper trace (BUN at feature index {bun_idx})")
    print("=" * 76)

    # 1. Check BP_RENAL_FILTRATION's state change
    bp_renal_local = node_index["process"]["BP_RENAL_FILTRATION"]
    bp_renal_batched = torch.arange(B) * 30 + bp_renal_local
    diff_bp_renal = (h_tamp["process"][bp_renal_batched] - h_base["process"][bp_renal_batched]).abs().max().item()
    print(f"\n1. BP_RENAL_FILTRATION state change (BUN's process):")
    print(f"   max diff = {diff_bp_renal:.10e}  "
          f"[{'CHANGED' if diff_bp_renal > 1e-6 else 'UNCHANGED (BUG!)'}]")

    # 2. Check every process's state change
    print(f"\n2. All process state changes (sorted, top 10):")
    proc_changes = []
    for p_local in range(30):
        p_batched = torch.arange(B) * 30 + p_local
        d = (h_tamp["process"][p_batched] - h_base["process"][p_batched]).abs().max().item()
        if d > 1e-8:
            proc_changes.append((process_inv[p_local], d))
    proc_changes.sort(key=lambda x: -x[1])
    for name, d in proc_changes[:10]:
        print(f"   {name:34s}  diff={d:.6e}")
    if not proc_changes:
        print("   (no processes changed!)")

    # 3. For each disease, does its readout pool change?
    print(f"\n3. Per-disease readout pool change:")
    for d_idx, d_id in enumerate(disease_order_ids):
        groups = compute_pool(model, h_base, e_idx, d_idx, B, device)
        groups_t = compute_pool(model, h_tamp, e_idx, d_idx, B, device)
        total_diff = 0.0
        for (name, h_b, _), (_, h_t, _) in zip(groups, groups_t):
            total_diff = max(total_diff, (h_t - h_b).abs().max().item())
        logit_diff = (logits_tamp[:, d_idx] - logits_base[:, d_idx]).abs().max().item()
        marker = ""
        if d_id == "D_DIABETES" and total_diff < 1e-6 and logit_diff > 1e-6:
            marker = "  <-- LOGIT CHANGES BUT POOL DOESN'T: readout bug"
        elif total_diff > 1e-6 and logit_diff < 1e-6:
            marker = "  <-- POOL CHANGES BUT LOGIT DOESN'T: attention ignores it"
        print(f"   {d_id:24s}  pool_diff={total_diff:.6e}  logit_diff={logit_diff:.6e}{marker}")


if __name__ == "__main__":
    main()