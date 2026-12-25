#!/usr/bin/env python3
"""Phase 2 verification — sanity checks on all Phase 2 outputs."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
P2 = ROOT / "data" / "graph" / "phase2"
P2E = ROOT / "data" / "graph" / "phase2_external"
SCHEMA = P2 / "schema"


def load_json(p):
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def main() -> int:
    errors = []
    warnings = []

    # ---- Files exist ----
    required = {
        "train_feature_values": P2 / "feature_values.npy",
        "train_feature_missing": P2 / "feature_missing.npy",
        "train_labels": P2 / "labels.npy",
        "train_labels_present": P2 / "labels_present.npy",
        "train_patient_ids": P2 / "patient_ids.csv",
        "train_split": P2 / "split_index.json",
        "train_preprocessing": P2 / "preprocessing_stats.json",
        "ext_feature_values": P2E / "feature_values.npy",
        "ext_feature_missing": P2E / "feature_missing.npy",
        "ext_labels": P2E / "labels.npy",
        "ext_labels_present": P2E / "labels_present.npy",
        "schema_node_index": SCHEMA / "node_index.json",
        "schema_disease_order": SCHEMA / "disease_order.json",
        "schema_mask_plan": SCHEMA / "mask_plan.json",
        "schema_summary": SCHEMA / "schema_summary.json",
    }
    for k, p in required.items():
        if not p.exists():
            errors.append({"check": "file_missing", "name": k, "path": str(p)})

    if errors:
        print("FATAL: missing files, aborting.")
        for e in errors:
            print(" ", e)
        return 1

    # ---- Load ----
    X_tr = np.load(P2 / "feature_values.npy")
    M_tr = np.load(P2 / "feature_missing.npy")
    y_tr = np.load(P2 / "labels.npy")
    yp_tr = np.load(P2 / "labels_present.npy")
    X_ex = np.load(P2E / "feature_values.npy")
    M_ex = np.load(P2E / "feature_missing.npy")
    y_ex = np.load(P2E / "labels.npy")
    yp_ex = np.load(P2E / "labels_present.npy")
    ids_tr = pd.read_csv(P2 / "patient_ids.csv")
    ids_ex = pd.read_csv(P2E / "patient_ids.csv")
    split = load_json(P2 / "split_index.json")
    pp = load_json(P2 / "preprocessing_stats.json")
    node_idx = load_json(SCHEMA / "node_index.json")
    dis_order = load_json(SCHEMA / "disease_order.json")
    mask_plan = load_json(SCHEMA / "mask_plan.json")
    schema_summary = load_json(SCHEMA / "schema_summary.json")

    # ---- Shape checks ----
    checks = []

    def chk(name, cond, detail=None):
        checks.append({"check": name, "pass": bool(cond), "detail": detail})
        if not cond:
            errors.append({"check": name, "detail": detail})

    chk("train_n_patients_is_18425", X_tr.shape[0] == 18425, {"got": X_tr.shape[0]})
    chk("ext_n_patients_is_3425", X_ex.shape[0] == 3425, {"got": X_ex.shape[0]})
    chk("n_features_is_104", X_tr.shape[1] == 104 and X_ex.shape[1] == 104,
        {"train": X_tr.shape[1], "ext": X_ex.shape[1]})
    chk("n_diseases_is_7", y_tr.shape[1] == 7 and y_ex.shape[1] == 7,
        {"train": y_tr.shape[1], "ext": y_ex.shape[1]})
    chk("missing_matches_values_train", M_tr.shape == X_tr.shape)
    chk("missing_matches_values_ext", M_ex.shape == X_ex.shape)
    chk("labels_present_matches_labels", yp_tr.shape == y_tr.shape)
    chk("labels_present_matches_labels_ext", yp_ex.shape == y_ex.shape)

    # ---- No NaN in scaled features (all imputed) ----
    chk("train_no_nan_after_imputation", not np.isnan(X_tr).any())
    chk("ext_no_nan_after_imputation", not np.isnan(X_ex).any())

    # ---- Split ----
    train_idx = split["train_indices"]
    val_idx = split["val_indices"]
    chk("split_covers_all", len(set(train_idx) | set(val_idx)) == len(X_tr))
    chk("split_disjoint", len(set(train_idx) & set(val_idx)) == 0)
    chk("split_ratio_80_20", abs(len(train_idx) / len(X_tr) - 0.8) < 0.01)

    # ---- Schema ----
    chk("node_index_has_104_features", len(node_idx["feature"]) == 104,
        {"got": len(node_idx["feature"])})
    chk("node_index_has_98_concepts", len(node_idx["concept"]) == 98,
        {"got": len(node_idx["concept"])})
    chk("node_index_has_30_processes", len(node_idx["process"]) == 30,
        {"got": len(node_idx["process"])})
    chk("node_index_has_7_diseases", len(node_idx["disease"]) == 7,
        {"got": len(node_idx["disease"])})

    # ---- Feature order aligns between preprocessing_stats and schema ----
    feat_order = pp["features"]
    for f in feat_order:
        if f not in node_idx["feature"]:
            errors.append({"check": "feature_order_mismatch", "feature": f})
            break
    chk("feature_order_consistent", not any(
        e.get("check") == "feature_order_mismatch" for e in errors))

    # ---- Mask plan ----
    expected_mask_counts = {
        "D_DIABETES": 2,
        "D_HYPERTENSION": 8,
        "D_CKD": 4,
        "D_DYSLIPIDEMIA": 3,
        "D_CVD": 5,
        "D_METABOLIC_SYNDROME": 12,
        "D_LIVER_DISEASE": 4,
    }
    for d, exp in expected_mask_counts.items():
        got = len(mask_plan.get(d, []))
        chk(f"mask_count_{d}", got == exp, {"expected": exp, "got": got})

    # ---- Mask indices in bounds ----
    for d, idxs in mask_plan.items():
        for i in idxs:
            if not (0 <= i < 104):
                errors.append({"check": "mask_index_out_of_range",
                               "disease": d, "index": i})
                break

    # ---- Disease order covers all 7 ----
    chk("disease_order_has_7", len(dis_order) == 7,
        {"got": len(dis_order)})
    chk("disease_order_indices_sequential",
        sorted([d["label_index"] for d in dis_order]) == list(range(7)))

    # ---- Patient IDs ----
    chk("train_patient_ids_count", len(ids_tr) == X_tr.shape[0],
        {"ids": len(ids_tr), "values": X_tr.shape[0]})
    chk("ext_patient_ids_count", len(ids_ex) == X_ex.shape[0])

    # ---- Sanity: osmolality NOT in the diabetes mask ----
    osm_idx = None
    for j, f in enumerate(feat_order):
        if f == "LBXSOSSI":
            osm_idx = j
            break
    if osm_idx is not None:
        chk("osmolality_not_in_diabetes_mask",
            osm_idx not in mask_plan.get("D_DIABETES", []),
            {"osmolality_index": osm_idx})
        chk("osmolality_not_in_mets_mask",
            osm_idx not in mask_plan.get("D_METABOLIC_SYNDROME", []))

    # ---- Label prevalence matches expectations ----
    label_names = [d["disease_id"] for d in dis_order]
    for j, name in enumerate(label_names):
        pos = int(np.nansum(y_tr[:, j] == 1))
        present = int(yp_tr[:, j].sum())
        if present == 0:
            warnings.append({"check": "empty_labels", "disease": name})
            continue
        prev = pos / present
        chk(f"prevalence_sensible_{name}", 0.02 < prev < 0.95,
            {"prevalence": round(prev, 4), "positives": pos, "labelled": present})

    # ---- Print report ----
    print("=" * 78)
    print("PHASE 2 VERIFICATION")
    print("=" * 78)
    passed = sum(1 for c in checks if c["pass"])
    failed = [c for c in checks if not c["pass"]]
    print(f"Checks: {passed}/{len(checks)} passed, {len(failed)} failed")
    if failed:
        print("Failures:")
        for c in failed:
            print(f"  [FAIL] {c['check']}: {c['detail']}")
    if warnings:
        print(f"\nWarnings ({len(warnings)}):")
        for w in warnings:
            print(f"  {w}")
    if errors:
        print(f"\nERRORS ({len(errors)}):")
        for e in errors[:10]:
            print(f"  {e}")
        return 2
    if warnings:
        return 0  # warnings are ok
    print("\nAll checks passed.")
    print(f"\nReady for Phase 3 (HGT training).")
    return 0


if __name__ == "__main__":
    sys.exit(main())