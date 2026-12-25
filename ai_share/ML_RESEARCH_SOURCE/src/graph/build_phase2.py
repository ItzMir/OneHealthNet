#!/usr/bin/env python3
"""
Phase 2 — Build patient tensors + KG schema template (consolidated).

Consumes: Phase 1D artifacts (unified nodes, predictive edges, mask plan) +
          raw NHANES master CSVs.
Produces: per-patient tensors for training + external cohort, KG schema
          (node index, edge index files, disease order, feature-level mask
          plan), preprocessing stats fit ONLY on the training split.

Designed to be Python 3.13-safe — no torch dependency, so it runs in .venv-1.
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
PROCESSED = ROOT / "data" / "processed"
P1D = ROOT / "data" / "graph" / "phase1d"
P2 = ROOT / "data" / "graph" / "phase2"
P2E = ROOT / "data" / "graph" / "phase2_external"
SCHEMA = P2 / "schema"
for d in (P2, P2E, SCHEMA):
    d.mkdir(parents=True, exist_ok=True)

TRAIN_FRAC = 0.8
SPLIT_SEED = 42


def load_json(p):
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(obj, p):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2)


def main() -> int:
    errors = []

    # ==================================================================
    # 1. Load inputs
    # ==================================================================
    print("Loading artifacts...")
    paths = {
        "feature_names": PROCESSED / "feature_names.json",
        "master_train": PROCESSED / "labeled_master_all_cycles.csv",
        "master_ext": PROCESSED / "labeled_external_2021_2023.csv",
        "kg_nodes": P1D / "unified_kg_nodes.csv",
        "kg_edges": P1D / "unified_kg_edges_predictive.csv",
        "kg_masks": P1D / "per_disease_concept_masks.csv",
    }
    for k, p in paths.items():
        if not p.exists():
            print(f"FATAL: missing {k}: {p}")
            return 1
    feature_names = load_json(paths["feature_names"])
    df_train = pd.read_csv(paths["master_train"], low_memory=False)
    df_ext = pd.read_csv(paths["master_ext"], low_memory=False)
    kg_nodes = pd.read_csv(paths["kg_nodes"], dtype=str, keep_default_na=False)
    kg_edges = pd.read_csv(paths["kg_edges"], dtype=str, keep_default_na=False)
    kg_masks = pd.read_csv(paths["kg_masks"], dtype=str, keep_default_na=False)
    print(f"  train: {df_train.shape}, ext: {df_ext.shape}")

    # ==================================================================
    # 2. Canonical feature order
    # ==================================================================
    union = set()
    for feats in feature_names.values():
        union.update(feats)

    # CRITICAL: feature column order MUST match node_index["feature"], which
    # is built in kg_nodes file order. Sorting here would misalign X[:, i]
    # with graph feature node i, silently feeding every feature's values to
    # the wrong variable in the graph.
    schema_feature_nodes = [
        r["node_id"] for _, r in kg_nodes.iterrows()
        if r["node_type"] == "feature"
    ]
    schema_feature_set = set(schema_feature_nodes)
    missing_from_schema = union - schema_feature_set
    extra_in_schema = schema_feature_set - union
    if missing_from_schema or extra_in_schema:
        print(f"  FATAL: feature union / schema mismatch")
        print(f"    missing_from_schema: {sorted(missing_from_schema)}")
        print(f"    extra_in_schema:     {sorted(extra_in_schema)}")
        return 1
    features = schema_feature_nodes
    print(f"  canonical feature union: {len(features)} (schema-ordered)")
    if len(features) != 104:
        errors.append({"check": "feature_union_size", "got": len(features), "expected": 104})

    # Every feature must exist in the training master AND in the KG schema
    missing_from_train = [f for f in features if f not in df_train.columns]
    if missing_from_train:
        errors.append({"check": "features_missing_from_master", "detail": missing_from_train})

    # ==================================================================
    # 3. Disease order — must come from schema (node_index) to match
    #    the label tensor columns Phase 3 will consume.
    # ==================================================================
    feature_nodes = set(kg_nodes[kg_nodes["node_type"] == "feature"]["node_id"])
    missing_from_kg = sorted(set(features) - feature_nodes)
    if missing_from_kg:
        errors.append({"check": "features_missing_from_kg", "detail": missing_from_kg})

    # CRITICAL: disease ordering must match node_index["disease"] construction,
    # which iterates kg_nodes in file order. Sorting here would misalign the
    # disease readout with edge_index_*.npy targets, silently scrambling labels.
    disease_nodes = []
    _seen_diseases = set()
    for _, r in kg_nodes.iterrows():
        if r["node_type"] == "disease" and r["node_id"] not in _seen_diseases:
            disease_nodes.append(r["node_id"])
            _seen_diseases.add(r["node_id"])
    disease_order = [{"disease_id": d, "label_index": i}
                      for i, d in enumerate(disease_nodes)]
    # Mapping from D_X to the raw label column (label_x)
    def label_col_for(d_id):
        return "label_" + d_id.replace("D_", "", 1).lower()

    # Sanity: every disease's label column must exist in the master
    for d in disease_nodes:
        col = label_col_for(d)
        if col not in df_train.columns:
            errors.append({"check": "missing_label_column", "disease": d, "column": col})

    if errors:
        print("FATAL: errors before vectorization:")
        for e in errors:
            print(" ", e)
        return 1

    # ==================================================================
    # 4. Vectorize features (preserve NaN, build missing mask)
    # ==================================================================
    def vectorize(df, feats):
        n, k = len(df), len(feats)
        vals = np.full((n, k), np.nan, dtype=np.float64)
        for j, f in enumerate(feats):
            if f in df.columns:
                vals[:, j] = pd.to_numeric(df[f], errors="coerce").to_numpy()
        return vals, np.isnan(vals)

    print("\nVectorizing features...")
    X_tr_raw, M_tr = vectorize(df_train, features)
    X_ex_raw, M_ex = vectorize(df_ext, features)

    # ==================================================================
    # 5. Vectorize labels in schema order
    # ==================================================================
    def vectorize_labels(df):
        n = len(df)
        y = np.full((n, len(disease_nodes)), np.nan, dtype=np.float64)
        for d in disease_nodes:
            j = next(i for i, dd in enumerate(disease_order) if dd["disease_id"] == d)
            col = label_col_for(d)
            y[:, j] = pd.to_numeric(df[col], errors="coerce").to_numpy()
        return y, ~np.isnan(y)

    y_tr, Yp_tr = vectorize_labels(df_train)
    y_ex, Yp_ex = vectorize_labels(df_ext)

    # ==================================================================
    # 6. Train/val split + preprocessing fit on TRAIN SPLIT ONLY
    # ==================================================================
    rng = np.random.default_rng(SPLIT_SEED)
    perm = rng.permutation(len(df_train))
    n_train = int(len(df_train) * TRAIN_FRAC)
    train_idx = perm[:n_train].tolist()
    val_idx = perm[n_train:].tolist()

    with np.errstate(all="ignore"):
        train_medians = np.nanmedian(X_tr_raw[train_idx], axis=0)
        train_means = np.nanmean(X_tr_raw[train_idx], axis=0)
        train_stds = np.nanstd(X_tr_raw[train_idx], axis=0)
    train_stds = np.where(train_stds < 1e-8, 1.0, train_stds)
    # Guard: any all-NaN feature -> median 0, mean 0 (won't break scaler)
    train_medians = np.where(np.isnan(train_medians), 0.0, train_medians)

    def transform(raw, medians, means, stds):
        imputed = np.where(np.isnan(raw), medians[None, :], raw)
        scaled = (imputed - means[None, :]) / stds[None, :]
        return scaled.astype(np.float32)

    X_tr = transform(X_tr_raw, train_medians, train_means, train_stds)
    X_ex = transform(X_ex_raw, train_medians, train_means, train_stds)

    # ==================================================================
    # 7. Save tensors
    # ==================================================================
    print("\nSaving patient tensors...")
    np.save(P2 / "feature_values.npy", X_tr)
    np.save(P2 / "feature_missing.npy", M_tr)
    np.save(P2 / "labels.npy", y_tr.astype(np.float32))
    np.save(P2 / "labels_present.npy", Yp_tr)
    np.save(P2E / "feature_values.npy", X_ex)
    np.save(P2E / "feature_missing.npy", M_ex)
    np.save(P2E / "labels.npy", y_ex.astype(np.float32))
    np.save(P2E / "labels_present.npy", Yp_ex)

    # Patient IDs
    def ids_frame(df):
        out = pd.DataFrame()
        if "SEQN" in df.columns:
            out["seqn"] = df["SEQN"].astype("Int64")
        if "cycle" in df.columns:
            out["cycle"] = df["cycle"]
        return out

    ids_frame(df_train).to_csv(P2 / "patient_ids.csv", index=False)
    ids_frame(df_ext).to_csv(P2E / "patient_ids.csv", index=False)

    write_json({
        "seed": SPLIT_SEED, "train_frac": TRAIN_FRAC,
        "n_total": int(len(df_train)),
        "n_train": len(train_idx), "n_val": len(val_idx),
        "train_indices": train_idx, "val_indices": val_idx,
    }, P2 / "split_index.json")

    write_json({
        "features": features,
        "n_features": len(features),
        "medians": train_medians.tolist(),
        "means": train_means.tolist(),
        "stds": train_stds.tolist(),
        "fit_on": "train_split_only (80% of labeled_master_all_cycles)",
        "split_seed": SPLIT_SEED,
        "imputation": "median",
        "scaling": "standard (mean/std)",
    }, P2 / "preprocessing_stats.json")
    print(f"  train tensors: {X_tr.shape}, ext tensors: {X_ex.shape}")

    # ==================================================================
    # 8. Build schema — node index, edge index, disease order, masks
    # ==================================================================
    print("\nBuilding schema template...")
    node_index = defaultdict(dict)
    for _, r in kg_nodes.iterrows():
        node_index[r["node_type"]][r["node_id"]] = len(node_index[r["node_type"]])
    node_index = {k: dict(v) for k, v in node_index.items()}
    # Sanity: disease_order must match node_index["disease"] exactly
    for _i, _d_id in enumerate(disease_nodes):
        assert node_index["disease"][_d_id] == _i, (
            f"BUG: disease_order[{_i}]={_d_id} but node_index assigns "
            f"{node_index['disease'][_d_id]}. Edge arrays use node_index "
            f"ordering, so mismatch would cause mislabeled predictions."
        )
    # Sanity: feature column order must match node_index["feature"]
    for _i, _f_name in enumerate(features):
        assert node_index["feature"][_f_name] == _i, (
            f"BUG: features[{_i}]={_f_name} but node_index assigns "
            f"{node_index['feature'][_f_name]}. X[:, i] would be mismatched."
        )
    write_json(node_index, SCHEMA / "node_index.json")
    write_json(disease_order, SCHEMA / "disease_order.json")

    # Edge index files
    rel_groups = defaultdict(list)
    for _, r in kg_edges.iterrows():
        key = (r["source_type"], r["relation"], r["target_type"])
        rel_groups[key].append((r["source_id"], r["target_id"]))

    edge_files = {}
    for (src_t, rel, dst_t), pairs in rel_groups.items():
        src_map, dst_map = node_index[src_t], node_index[dst_t]
        arr = np.empty((2, len(pairs)), dtype=np.int32)
        for k, (s, d) in enumerate(pairs):
            arr[0, k] = src_map[s]
            arr[1, k] = dst_map[d]
        fname = f"edge_index_{src_t}__{rel}__{dst_t}.npy"
        np.save(SCHEMA / fname, arr)
        edge_files[f"{src_t}__{rel}__{dst_t}"] = {
            "file": fname, "num_edges": int(len(pairs)),
        }

    # Mask plan: expand concept-level to feature-level indices
    feat_to_idx = {f: i for i, f in enumerate(features)}
    mask_feat = defaultdict(list)
    mask_concepts = defaultdict(list)
    mask_unknown = []
    for _, r in kg_masks.iterrows():
        d_id = r["disease_id"]
        c_id = r["concept_id"]
        mask_concepts[d_id].append(c_id)
        for f in (r["source_features"].split(";") if r["source_features"] else []):
            f = f.strip()
            if not f:
                continue
            if f not in feat_to_idx:
                mask_unknown.append({"disease": d_id, "concept": c_id, "feature": f})
            else:
                mask_feat[d_id].append(feat_to_idx[f])
    mask_feat = {d: sorted(set(v)) for d, v in mask_feat.items()}
    mask_concepts = {d: sorted(set(v)) for d, v in mask_concepts.items()}

    write_json(mask_feat, SCHEMA / "mask_plan.json")
    write_json(mask_concepts, SCHEMA / "mask_plan_concepts.json")
    if mask_unknown:
        print(f"  WARN: {len(mask_unknown)} unknown features in mask plan")

    # Summary
    summary = {
        "node_counts": {t: len(m) for t, m in node_index.items()},
        "edge_files": edge_files,
        "total_edges": sum(e["num_edges"] for e in edge_files.values()),
        "disease_order": disease_order,
        "mask_plan_features": {d: {"n_features_masked": len(mask_feat.get(d, [])),
                                   "n_concepts": len(mask_concepts.get(d, [])),
                                   "feature_indices": mask_feat.get(d, []),
                                   "concepts": mask_concepts.get(d, [])}
                                for d in disease_nodes},
        "notes": [
            "labels.npy columns follow disease_order.json: "
            + ", ".join(d["disease_id"] for d in disease_order),
            "features.npy columns follow preprocessing_stats.json['features'].",
            "Sodium/osmolality/BUN are NOT in any feature-level mask for "
            "diabetes or MetS; their isolation from those diseases is enforced "
            "topologically by BP_BP_ELECTROLYTE_BALANCE feeding only D_HYPERTENSION.",
        ],
    }
    write_json(summary, SCHEMA / "schema_summary.json")
    print(f"  node counts: {summary['node_counts']}")
    print(f"  edge relations: {len(edge_files)}, total edges: {summary['total_edges']}")

    # ==================================================================
    # 9. Verification (inline)
    # ==================================================================
    print("\nVerifying Phase 2 outputs...")
    checks = []
    def chk(name, cond, detail=None):
        checks.append({"check": name, "pass": bool(cond), "detail": detail})

    chk("train_n_18425", X_tr.shape[0] == 18425, {"got": X_tr.shape[0]})
    chk("ext_n_3425", X_ex.shape[0] == 3425, {"got": X_ex.shape[0]})
    chk("n_features_104", X_tr.shape[1] == 104, {"got": X_tr.shape[1]})
    chk("n_diseases_7", y_tr.shape[1] == 7, {"got": y_tr.shape[1]})
    chk("no_nan_train", not np.isnan(X_tr).any())
    chk("no_nan_ext", not np.isnan(X_ex).any())
    chk("split_disjoint", len(set(train_idx) & set(val_idx)) == 0)
    chk("split_covers", len(set(train_idx) | set(val_idx)) == len(df_train))
    chk("split_ratio", abs(len(train_idx) / len(df_train) - 0.8) < 0.01)
    chk("node_index_104_features", len(node_index["feature"]) == 104)
    chk("node_index_98_concepts", len(node_index["concept"]) == 98)
    chk("node_index_30_processes", len(node_index["process"]) == 30)
    chk("node_index_7_diseases", len(node_index["disease"]) == 7)

    expected_mask_counts = {
        "D_DIABETES": 2, "D_HYPERTENSION": 8, "D_CKD": 4,
        "D_DYSLIPIDEMIA": 3, "D_CVD": 5,
        "D_METABOLIC_SYNDROME": 12, "D_LIVER_DISEASE": 4,
    }
    for d, exp in expected_mask_counts.items():
        chk(f"mask_count_{d}", len(mask_feat.get(d, [])) == exp,
            {"expected": exp, "got": len(mask_feat.get(d, []))})

    # Osmolality NOT in diabetes/MetS feature masks
    for fname in ("LBXSOSSI", "LBXSNASI", "LBXSBU"):
        if fname in feat_to_idx:
            i = feat_to_idx[fname]
            chk(f"{fname}_not_in_diabetes_mask", i not in mask_feat.get("D_DIABETES", []))
            chk(f"{fname}_not_in_mets_mask", i not in mask_feat.get("D_METABOLIC_SYNDROME", []))

    # Label prevalence
    label_prevalence = {}
    for j, d_id in enumerate(disease_nodes):
        pos = int(np.nansum(y_tr[:, j] == 1))
        present = int(Yp_tr[:, j].sum())
        prev = pos / max(1, present)
        label_prevalence[d_id] = {"positives": pos, "labelled": present,
                                   "prevalence": round(prev, 4)}
        chk(f"prevalence_{d_id}_sensible", 0.02 < prev < 0.95, {"prev": round(prev, 4)})

    failed = [c for c in checks if not c["pass"]]
    if failed:
        errors.extend(failed)

    # ==================================================================
    # 10. Console
    # ==================================================================
    verdict = "PASS" if not failed else "FAIL"
    print()
    print("=" * 78)
    print(f"PHASE 2 BUILD  [{verdict}]")
    print("=" * 78)
    print(f"  train: {X_tr.shape}  ext: {X_ex.shape}")
    print(f"  train/val split: {len(train_idx)} / {len(val_idx)}  (seed={SPLIT_SEED})")
    print(f"  features: {len(features)}")
    print(f"  missing rate (train): {M_tr.mean():.2%}")
    print(f"  missing rate (ext):   {M_ex.mean():.2%}")
    print()
    print("Label prevalence (train):")
    for d_id in disease_nodes:
        p = label_prevalence[d_id]
        print(f"  {d_id:24s}  {p['positives']:5d}/{p['labelled']:5d}  ({p['prevalence']:.3f})")
    print()
    print(f"Node counts: {summary['node_counts']}")
    print(f"Edge relations: {len(edge_files)}")
    for name, info in sorted(edge_files.items()):
        print(f"  {name:48s}  {info['num_edges']:4d}")
    print()
    print("Mask plan (feature indices per disease):")
    for d in disease_nodes:
        info = summary["mask_plan_features"][d]
        print(f"  {d:24s}  {info['n_features_masked']:2d} features "
              f"({info['n_concepts']} concepts)")
    print()
    print(f"Checks: {len(checks) - len(failed)}/{len(checks)} passed")
    if failed:
        for c in failed:
            print(f"  [FAIL] {c['check']}: {c['detail']}")
        return 2
    print()
    print(f"Outputs:")
    print(f"  {P2.relative_to(ROOT)}")
    print(f"  {P2E.relative_to(ROOT)}")
    print(f"  {SCHEMA.relative_to(ROOT)}")
    print()
    print("Phase 2 complete. Ready for Phase 3.")
    return 0


if __name__ == "__main__":
    sys.exit(main())