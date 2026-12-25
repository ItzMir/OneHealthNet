"""
Builds per-fold tensors (numpy only) from the existing Phase 2 arrays, so that the GNN and the
tabular model see EXACTLY the same patients, features, folds and preprocessing.

Phase 2 stored values are already median-imputed and standardised with statistics fitted on a
random 80% split (which includes rows from later cycles). We invert that (raw = z*std+mean,
NaN where missing) and refit imputer/scaler on each fold's TRAIN rows only.

fold = 3,4,5,6  -> train on cycles < fold, test on cycle == fold (no external used)
fold = "final"  -> train on all 7 cycles (val = random 15%), test_idx empty;
                   evaluate on the external cohort with load_external().
"""
import json
import numpy as np

from splits import forward_chaining_folds, Preprocessor


def _raw_from_phase2(d, stats):
    X = np.load(f"{d}/feature_values.npy").astype(np.float64)
    M = np.load(f"{d}/feature_missing.npy").astype(bool)
    raw = X * np.asarray(stats["stds"]) + np.asarray(stats["means"])
    raw[M] = np.nan
    return raw, M


def load_fold(phase2_dir, fold, seed=42, val_frac=0.15):
    import pandas as pd
    d = phase2_dir.rstrip("/")
    stats = json.load(open(f"{d}/preprocessing_stats.json"))
    ni = json.load(open(f"{d}/schema/node_index.json"))
    feats = [k for k, _ in sorted(ni["feature"].items(), key=lambda kv: kv[1])]
    assert feats == stats["features"], "feature order in node_index != preprocessing_stats"
    cycle = pd.read_csv(f"{d}/patient_ids.csv")["cycle"].values
    raw, _ = _raw_from_phase2(d, stats)
    if fold == "final":
        rng = np.random.default_rng([seed, 99])
        perm = rng.permutation(len(cycle)); n_val = int(round(val_frac * len(perm)))
        sp = {"train": np.sort(perm[n_val:]), "val": np.sort(perm[:n_val]), "test": np.array([], dtype=int)}
    else:
        sp = [f for f in forward_chaining_folds(cycle, (int(fold),), val_frac, seed)][0]
    prep = Preprocessor().fit(raw[sp["train"]])           # TRAIN rows only
    X, M = prep.transform(raw)
    # Features that do not exist anywhere in the training window (introduced in later NHANES cycles,
    # e.g. RIDRETH3 from 2011-12) are treated as UNAVAILABLE everywhere: value 0, flagged missing.
    # Otherwise the model would meet never-trained inputs at test time.
    unavailable = np.where(M[sp["train"]].all(axis=0))[0]
    X[:, unavailable] = 0.0
    M[:, unavailable] = True
    prep.unavailable_ = unavailable
    return {
        "X": X, "M": M, "unavailable": unavailable.tolist(),
        "y": np.load(f"{d}/labels.npy").astype(np.float32),
        "yp": np.load(f"{d}/labels_present.npy").astype(bool),
        "train_idx": sp["train"], "val_idx": sp["val"], "test_idx": sp["test"],
        "cycle": cycle, "feature_names": feats, "prep": prep,
        "disease_ids": [x["disease_id"] if isinstance(x, dict) else x
                        for x in json.load(open(f"{d}/schema/disease_order.json"))],
    }


def load_external(phase2_external_dir, phase2_dir, prep):
    """External cohort (2021-23) transformed with a fold's TRAIN-fitted preprocessor."""
    stats = json.load(open(f"{phase2_dir.rstrip('/')}/preprocessing_stats.json"))
    raw, _ = _raw_from_phase2(phase2_external_dir.rstrip("/"), stats)
    X, M = prep.transform(raw)
    ua = getattr(prep, "unavailable_", np.array([], dtype=int))
    X[:, ua] = 0.0
    M[:, ua] = True
    e = phase2_external_dir.rstrip("/")
    return {"X": X, "M": M,
            "y": np.load(f"{e}/labels.npy").astype(np.float32),
            "yp": np.load(f"{e}/labels_present.npy").astype(bool)}
