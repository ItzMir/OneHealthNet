#!/usr/bin/env python3
"""Topology verification using an EMPTY mask (tests wiring, not masking).

Using an empty mask ensures tampering a feature propagates through the graph.
Using the diabetes mask hid LBXGH (which IS in the diabetes mask), producing
a false negative. This version tests pure graph topology.
"""
import json
import sys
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


def main():
    torch.manual_seed(0); np.random.seed(0)
    device = torch.device("cpu")
    artifacts = load_phase2()
    tr = artifacts["train"]
    disease_order_ids = artifacts["disease_order_ids"]
    schema_tensors = artifacts["schema_tensors"]

    with open(ROOT / "data/graph/phase2/preprocessing_stats.json") as f:
        features = json.load(f)["features"]
    with open(ROOT / "data/graph/phase2/schema/node_index.json") as f:
        node_index = json.load(f)
    proc_inv = {v: k for k, v in node_index["process"].items()}

    model = OneHealthRGCN(schema_tensors, disease_order_ids,
                          feature_dim=3, hidden=128, num_layers=3, dropout=0.2).to(device)
    model.eval()

    B = 8
    X_base = tr["X"][:B].clone()
    M = torch.zeros(B, 104, dtype=torch.bool)
    empty_mask = []  # <-- KEY FIX: empty mask so tampering is not overwritten

    x_feat_base, e_idx = build_view_batch(X_base, M, empty_mask, schema_tensors, device)
    with torch.no_grad():
        h_base = compute_states(model, x_feat_base, e_idx, B, device)

    print("=" * 76)
    print("TOPOLOGY VERIFICATION with EMPTY mask (no training, ~5 sec)")
    print("=" * 76)
    print()

    all_pass = True
    cases = [
        ("LBXSBU",   {"BP_RENAL_FILTRATION"},          {"BP_GLUCOSE_REGULATION"}),
        ("LBXSNASI", {"BP_BP_ELECTROLYTE_BALANCE"},    {"BP_GLUCOSE_REGULATION", "BP_RENAL_FILTRATION"}),
        ("LBXSOSSI", {"BP_BP_ELECTROLYTE_BALANCE"},    {"BP_GLUCOSE_REGULATION", "BP_RENAL_FILTRATION"}),
        ("LBXGH",    {"BP_GLUCOSE_REGULATION"},        {"BP_RENAL_FILTRATION"}),
        ("LBXSCR",   {"BP_RENAL_FILTRATION"},          {"BP_GLUCOSE_REGULATION"}),
        ("LBXTC",    {"BP_LIPID_METABOLISM"},          {"BP_GLUCOSE_REGULATION"}),
    ]

    for feat_name, expected_procs, forbidden_procs in cases:
        feat_idx = features.index(feat_name)
        X_tamp = X_base.clone()
        X_tamp[:, feat_idx] = 10.0
        x_feat_tamp, _ = build_view_batch(X_tamp, M, empty_mask, schema_tensors, device)
        with torch.no_grad():
            h_tamp = compute_states(model, x_feat_tamp, e_idx, B, device)

        proc_diffs = {}
        for p_local in range(30):
            p_batched = torch.arange(B) * 30 + p_local
            d = (h_tamp["process"][p_batched] - h_base["process"][p_batched]).abs().max().item()
            proc_diffs[proc_inv[p_local]] = d

        changed = sorted([(k, v) for k, v in proc_diffs.items() if v > 1e-6],
                         key=lambda x: -x[1])

        print(f"{feat_name} (idx {feat_idx}):")
        if not changed:
            print(f"  [FAIL] no process changed")
            all_pass = False
            continue
        for p_name, d in changed[:3]:
            print(f"    {p_name:34s}  diff={d:.6e}")

        ok = True
        for p in expected_procs:
            if proc_diffs[p] < 1e-6:
                print(f"  [FAIL] {p} should change but doesn't")
                ok = False
        for p in forbidden_procs:
            if proc_diffs[p] > 1e-6:
                print(f"  [FAIL] {p} changed but should be disconnected")
                ok = False
        if ok:
            print(f"  [OK]   expected processes changed, forbidden processes unchanged")
        else:
            all_pass = False
        print()

    print("=" * 76)
    if all_pass:
        print("VERDICT: [PASS] - Graph topology is correct.")
        print("                  Feature ordering fix works.")
        return 0
    else:
        print("VERDICT: [FAIL] - Real graph issue remains.")
        return 1


if __name__ == "__main__":
    sys.exit(main())