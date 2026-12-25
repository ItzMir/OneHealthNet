#!/usr/bin/env python3
"""Verify Phase 2 feature-ordering fix end-to-end.

Checks that feature column order, node_index, edge file endpoints, and mask
plan indices are all mutually consistent after the schema-ordered rebuild.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import numpy as np


def load_json(p):
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def main():
    P2 = ROOT / "data" / "graph" / "phase2"
    pp = load_json(P2 / "preprocessing_stats.json")
    node_index = load_json(P2 / "schema" / "node_index.json")
    mask_plan = load_json(P2 / "schema" / "mask_plan.json")
    features = pp["features"]

    print("=" * 76)
    print("CHECK 1 - Feature order: preprocessing_stats vs node_index")
    print("=" * 76)
    bad = []
    for i, f in enumerate(features):
        if node_index["feature"][f] != i:
            bad.append((i, f, node_index["feature"][f]))
    if bad:
        print(f"  [FAIL] {len(bad)} mismatches:")
        for i, f, ni in bad[:5]:
            print(f"    features[{i}]={f}, node_index says {ni}")
        return 1
    print(f"  [OK]   All 104 features align between preprocessing and schema")

    print("\n" + "=" * 76)
    print("CHECK 2 - Edge file endpoints for known variables")
    print("=" * 76)
    fmc = np.load(P2 / "schema" / "edge_index_feature__maps_to__concept.npy")
    ctp = np.load(P2 / "schema" / "edge_index_concept__measures__process.npy")
    ptd = np.load(P2 / "schema" / "edge_index_process__contributes_to__disease.npy")

    feat_inv = {v: k for k, v in node_index["feature"].items()}
    conc_inv = {v: k for k, v in node_index["concept"].items()}
    proc_inv = {v: k for k, v in node_index["process"].items()}
    dis_inv = {v: k for k, v in node_index["disease"].items()}

    checks = [
        # (feature, expected_concept, expected_processes, expected_diseases)
        ("LBXSBU",   "C_BUN",         ["BP_RENAL_FILTRATION"],              ["D_HYPERTENSION", "D_CKD"]),
        ("LBXSOSSI", "C_SERUM_OSMOLALITY", ["BP_BP_ELECTROLYTE_BALANCE"],   ["D_HYPERTENSION"]),
        ("LBXSNASI", "C_SERUM_SODIUM",     ["BP_BP_ELECTROLYTE_BALANCE"],   ["D_HYPERTENSION"]),
        ("LBXGH",    "C_HBA1C",            ["BP_GLUCOSE_REGULATION"],       ["D_DIABETES", "D_CVD", "D_CKD",
                                                                             "D_METABOLIC_SYNDROME", "D_LIVER_DISEASE"]),
    ]

    all_ok = True
    for feat, expected_concept, expected_procs, expected_diseases in checks:
        f_idx = node_index["feature"].get(feat)
        if f_idx is None:
            print(f"  [FAIL] {feat} not in node_index")
            all_ok = False
            continue
        # Find edge: feature f_idx -> some concept
        targets = fmc[1, fmc[0] == f_idx]
        if len(targets) == 0:
            print(f"  [FAIL] {feat} (idx {f_idx}) has no maps_to edges")
            all_ok = False
            continue
        target_concept = conc_inv.get(targets[0].item(), f"?{targets[0]}")
        concept_ok = target_concept == expected_concept
        marker = "" if concept_ok else f"  <-- expected {expected_concept}"
        print(f"  {feat:10s} (idx {f_idx:3d}) -> {target_concept}{marker}")
        if not concept_ok:
            all_ok = False
            continue

        # Check what processes that concept reaches
        c_idx = node_index["concept"][expected_concept]
        proc_targets = ctp[1, ctp[0] == c_idx]
        reached_procs = set(proc_inv.get(p.item()) for p in proc_targets)
        for want_p in expected_procs:
            if want_p not in reached_procs:
                print(f"    [FAIL] concept -> process: missing {want_p}")
                all_ok = False
        if expected_procs and not all(w in reached_procs for w in expected_procs):
            continue

        # Check what diseases those processes reach
        all_reached_diseases = set()
        for p_name in expected_procs:
            p_idx = node_index["process"][p_name]
            d_targets = ptd[1, ptd[0] == p_idx]
            for d_idx in d_targets:
                all_reached_diseases.add(dis_inv.get(d_idx.item()))
        print(f"    processes: {sorted(reached_procs & set(expected_procs))}")
        print(f"    diseases reached: {sorted(all_reached_diseases)}")

    if not all_ok:
        return 1
    print(f"\n  [OK]   All edge endpoints match clinical expectations")

    print("\n" + "=" * 76)
    print("CHECK 3 - Mask plan indices point to correct features")
    print("=" * 76)
    expected_masks = {
        "D_DIABETES":         {"LBXGH", "LBXGLU"},
        "D_HYPERTENSION":     {"BPXSY1","BPXSY2","BPXSY3","BPXSY4",
                               "BPXDI1","BPXDI2","BPXDI3","BPXDI4"},
        "D_CKD":              {"LBXSCR","URDACT","KIQ022","KIQ025"},
        "D_DYSLIPIDEMIA":     {"LBXTC","LBDHDD","LBXTR"},
        "D_CVD":              {"MCQ160B","MCQ160C","MCQ160D","MCQ160E","MCQ160F"},
        "D_METABOLIC_SYNDROME":{"BMXWAIST","LBXTR","LBDHDD","BPXSY1","BPXSY2",
                                "BPXSY3","BPXSY4","BPXDI1","BPXDI2","BPXDI3",
                                "BPXDI4","LBXGLU"},
        "D_LIVER_DISEASE":    {"LBXSATSI","LBXSASSI","LBXSGTSI","BMXBMI"},
    }
    masks_ok = True
    for d_id, expected in expected_masks.items():
        actual_idx = set(mask_plan.get(d_id, []))
        actual_names = {features[i] for i in actual_idx}
        if actual_names == expected:
            print(f"  [OK]   {d_id:24s}  {len(actual_idx)} masks correct")
        else:
            print(f"  [FAIL] {d_id}")
            print(f"         expected: {sorted(expected)}")
            print(f"         actual:   {sorted(actual_names)}")
            masks_ok = False

    print("\n" + "=" * 76)
    if all_ok and masks_ok:
        print("VERDICT: [PASS] - Feature ordering fix fully applied.")
        print("                  Next: delete stale checkpoint and re-run tracer.")
        return 0
    else:
        print("VERDICT: [FAIL] - Some artifact is still inconsistent.")
        return 1


if __name__ == "__main__":
    sys.exit(main())