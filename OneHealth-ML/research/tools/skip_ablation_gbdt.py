import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score, average_precision_score
from sklearn.utils.class_weight import compute_sample_weight

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research" / "tools"))

from fold_data import load_fold
from schema_guard import ordered_names, schema_hash


def rooted(path):
    p = Path(path)
    return p if p.is_absolute() else ROOT / p


def patient_keys(df, seqn_col, cycle_col):
    seqn = pd.to_numeric(df[seqn_col], errors="raise")
    if seqn.isna().any():
        raise ValueError(f"Missing participant IDs in {seqn_col}")
    seqn = seqn.astype("int64").astype(str)

    cycle = (
        df[cycle_col].astype(str).str.strip().str.casefold()
        .str.replace(r"\s+", "", regex=True)
    )
    return seqn + "|" + cycle


def score(y, probabilities):
    y = np.asarray(y).astype(int)
    if len(y) < 2 or len(np.unique(y)) < 2:
        return {
            "auroc": None,
            "auprc": None,
            "n": int(len(y)),
            "positives": int(y.sum())
        }

    return {
        "auroc": float(roc_auc_score(y, probabilities)),
        "auprc": float(average_precision_score(y, probabilities)),
        "n": int(len(y)),
        "positives": int(y.sum())
    }


def make_model(seed, max_iter):
    return HistGradientBoostingClassifier(
        learning_rate=0.05,
        max_iter=max_iter,
        max_leaf_nodes=15,
        min_samples_leaf=20,
        l2_regularization=1.0,
        early_stopping=False,
        random_state=seed
    )


def main():
    parser = argparse.ArgumentParser(
        description="Matched strict versus skip-pattern GBDT ablation."
    )
    parser.add_argument("--phase2", default="data/graph/phase2")
    parser.add_argument("--policy-dir", default="research/policy")
    parser.add_argument("--out-dir", default="research/results/skip_ablation")
    parser.add_argument("--master", required=True)
    parser.add_argument("--folds", default="4,6")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-iter", type=int, default=200)
    args = parser.parse_args()

    phase2 = rooted(args.phase2)
    policy_dir = rooted(args.policy_dir)
    out_dir = rooted(args.out_dir)
    master_path = rooted(args.master)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Load and validate the two policies.
    strict = json.loads((policy_dir / "policy_strict.json").read_text(encoding="utf-8"))
    skipleak = json.loads((policy_dir / "policy_skipleak.json").read_text(encoding="utf-8"))
    meta = json.loads((policy_dir / "policy_skipleak.meta.json").read_text(encoding="utf-8"))

    node = json.loads(
        (phase2 / "schema" / "node_index.json").read_text(encoding="utf-8")
    )
    features = ordered_names(node["feature"])
    diseases = ordered_names(node["disease"])
    current_hash = schema_hash(features, diseases)

    if meta["schema_hash"] != current_hash:
        raise ValueError("Skip-leak policy schema hash does not match Phase 2 schema.")

    if set(strict) != set(diseases) or set(skipleak) != set(diseases):
        raise ValueError("Policy disease names do not match the Phase 2 schema.")

    expected_removed = {"DID040", "DIQ080", "DIQ160"}

    for disease in diseases:
        removed = set(strict[disease]) - set(skipleak[disease])
        added = set(skipleak[disease]) - set(strict[disease])

        expected = expected_removed if disease == "D_DIABETES" else set()

        if removed != expected or added:
            raise ValueError(
                f"Unexpected policy difference for {disease}: "
                f"removed={removed}, added={added}"
            )

    for policy in (strict, skipleak):
        for disease, names in policy.items():
            unknown = set(names) - set(features)
            if unknown:
                raise ValueError(f"Unknown features in {disease}: {unknown}")

    print("Policies validated.")
    print("Schema hash:", current_hash)
    print("Strict diabetes mask:", len(strict["D_DIABETES"]))
    print("Skip-leak diabetes mask:", len(skipleak["D_DIABETES"]))

    # Align master CSV BMI values to the Phase 2 participant ordering.
    master = pd.read_csv(master_path, low_memory=False)
    patient_ids = pd.read_csv(phase2 / "patient_ids.csv")

    required_master = {"SEQN", "cycle", "BMXBMI"}
    if not required_master.issubset(master.columns):
        raise ValueError(f"Master CSV requires columns: {required_master}")

    master_keys = patient_keys(master, "SEQN", "cycle")
    phase2_keys = patient_keys(patient_ids, "seqn", "cycle")

    if master_keys.duplicated().any():
        raise ValueError("Duplicate participant-cycle keys in master CSV.")
    if phase2_keys.duplicated().any():
        raise ValueError("Duplicate participant-cycle keys in Phase 2.")

    lookup = pd.Index(master_keys)
    positions = lookup.get_indexer(phase2_keys)

    if (positions < 0).any():
        missing_count = int((positions < 0).sum())
        raise ValueError(
            f"{missing_count} Phase 2 participants could not be matched to master CSV."
        )

    aligned_master = master.iloc[positions].reset_index(drop=True)
    bmi_all = pd.to_numeric(
        aligned_master["BMXBMI"], errors="coerce"
    ).to_numpy(dtype=float)

    print(f"Master rows aligned: {len(aligned_master):,}")
    print(f"Non-missing BMI: {int(np.isfinite(bmi_all).sum()):,}")

    folds = [int(x.strip()) for x in args.folds.split(",") if x.strip()]
    if not folds or any(f not in (3, 4, 5, 6) for f in folds):
        raise ValueError("Folds must be selected from 3,4,5,6.")

    result_rows = []
    liver_rows = []
    run_count = 0

    for fold in folds:
        print(f"\n{'=' * 60}")
        print(f"FOLD {fold}")
        print(f"{'=' * 60}")

        data = load_fold(str(phase2), fold, seed=42)

        if data["feature_names"] != features:
            raise ValueError("Loaded feature ordering differs from schema.")

        X = data["X"]
        y = data["y"]
        yp = data["yp"]

        train_idx = data["train_idx"]
        test_idx = data["test_idx"]

        if len(test_idx) == 0:
            raise ValueError(f"Fold {fold} has no test participants.")

        bmi_test = bmi_all[test_idx]

        print(
            f"Train participants: {len(train_idx):,} | "
            f"Test participants: {len(test_idx):,}"
        )

        # Train one binary classifier per disease and policy.
        for disease_idx, disease in enumerate(diseases):
            for policy_name, policy in (
                ("strict", strict),
                ("skipleak", skipleak)
            ):
                masked = set(policy[disease])
                keep_idx = np.array(
                    [i for i, name in enumerate(features) if name not in masked],
                    dtype=int
                )

                train_valid = (
                    yp[train_idx, disease_idx]
                    & np.isfinite(y[train_idx, disease_idx])
                )
                test_valid = (
                    yp[test_idx, disease_idx]
                    & np.isfinite(y[test_idx, disease_idx])
                )

                train_rows = train_idx[train_valid]
                test_rows = test_idx[test_valid]

                y_train = y[train_rows, disease_idx].astype(int)
                y_test = y[test_rows, disease_idx].astype(int)

                if len(np.unique(y_train)) != 2:
                    print(f"  SKIP {disease}/{policy_name}: training has one class.")
                    continue

                if len(keep_idx) == 0:
                    raise ValueError(f"No available features for {disease}.")

                X_train = X[train_rows][:, keep_idx]
                X_test = X[test_rows][:, keep_idx]

                model = make_model(args.seed, args.max_iter)
                weights = compute_sample_weight("balanced", y_train)
                model.fit(X_train, y_train, sample_weight=weights)

                probabilities = model.predict_proba(X_test)[:, 1]
                metrics = score(y_test, probabilities)

                row = {
                    "fold": fold,
                    "disease": disease,
                    "policy": policy_name,
                    "estimator": "HistGradientBoostingClassifier",
                    "seed": args.seed,
                    "features_used": int(len(keep_idx)),
                    "train_n": int(len(y_train)),
                    "train_positives": int(y_train.sum()),
                    "auroc": metrics["auroc"],
                    "auprc": metrics["auprc"],
                    "test_n": metrics["n"],
                    "test_positives": metrics["positives"]
                }
                result_rows.append(row)
                run_count += 1

                auc_text = (
                    "NA" if metrics["auroc"] is None
                    else f"{metrics['auroc']:.4f}"
                )
                print(
                    f"  {disease:26s} {policy_name:8s} "
                    f"AUROC={auc_text} features={len(keep_idx)}"
                )

                # Evaluate the liver model separately by BMI stratum.
                if disease == "D_LIVER_DISEASE":
                    bmi_for_labelled = bmi_test[test_valid]

                    strata = {
                        "all": np.ones(len(y_test), dtype=bool),
                        "bmi_lt_25": (
                            np.isfinite(bmi_for_labelled)
                            & (bmi_for_labelled < 25)
                        ),
                        "bmi_ge_25": (
                            np.isfinite(bmi_for_labelled)
                            & (bmi_for_labelled >= 25)
                        ),
                        "bmi_missing": ~np.isfinite(bmi_for_labelled)
                    }

                    for stratum_name, selector in strata.items():
                        subset_metrics = score(
                            y_test[selector],
                            probabilities[selector]
                        )
                        liver_rows.append({
                            "fold": fold,
                            "disease": disease,
                            "policy": policy_name,
                            "stratum": stratum_name,
                            "seed": args.seed,
                            "n": subset_metrics["n"],
                            "positives": subset_metrics["positives"],
                            "auroc": subset_metrics["auroc"],
                            "auprc": subset_metrics["auprc"]
                        })

    # Build paired policy differences.
    results = pd.DataFrame(result_rows)

    if results.empty:
        raise RuntimeError("No GBDT experiments completed.")

    strict_lookup = results[results["policy"] == "strict"].set_index(
        ["fold", "disease"]
    )

    def delta(row, metric):
        key = (row["fold"], row["disease"])
        if key not in strict_lookup.index:
            return np.nan
        strict_value = strict_lookup.loc[key, metric]
        if pd.isna(strict_value) or pd.isna(row[metric]):
            return np.nan
        return float(row[metric] - strict_value)

    results["delta_auroc_vs_strict"] = results.apply(
        lambda row: delta(row, "auroc"), axis=1
    )
    results["delta_auprc_vs_strict"] = results.apply(
        lambda row: delta(row, "auprc"), axis=1
    )

    results_path = out_dir / "skip_ablation.csv"
    liver_path = out_dir / "liver_bmi_stratum.csv"
    manifest_path = out_dir / "manifest.json"

    results.to_csv(results_path, index=False)
    pd.DataFrame(liver_rows).to_csv(liver_path, index=False)

    manifest = {
        "experiment": "strict_vs_skip_pattern_positive_control",
        "estimator": "sklearn.ensemble.HistGradientBoostingClassifier",
        "sklearn_version": sklearn.__version__,
        "seed": args.seed,
        "folds": folds,
        "max_iter": args.max_iter,
        "phase2_rows": int(X.shape[0]),
        "feature_count": int(X.shape[1]),
        "disease_order": diseases,
        "schema_hash": current_hash,
        "strict_policy": "policy_strict.json",
        "positive_control_policy": "policy_skipleak.json",
        "unmasked_positive_control_features": sorted(expected_removed),
        "master_csv": str(master_path),
        "master_rows": int(len(master)),
        "matched_participants": int(len(aligned_master)),
        "bmi_stratification_threshold": 25,
        "bmi_source": "BMXBMI from aligned master CSV; not model input for liver stratification",
        "preprocessing": "Existing fold_data.load_fold; train-fold-only imputer/scaler",
        "training": "Separate disease-specific classifier; labelled training rows only; balanced sample weights",
        "run_count": run_count,
        "result_file": str(results_path),
        "liver_stratum_file": str(liver_path),
        "note": (
            "Diagnostic positive-control ablation. HistGradientBoosting is not "
            "a substitute for the planned matched XGBoost/LightGBM/CatBoost benchmarks."
        )
    }

    manifest_path.write_text(
        json.dumps(manifest, indent=2) + "\n",
        encoding="utf-8"
    )

    print(f"\nCompleted classifier fits: {run_count}")
    print("Saved:", results_path)
    print("Saved:", liver_path)
    print("Saved:", manifest_path)
    print("\nMean AUROC by disease and policy:")
    print(
        results.groupby(["disease", "policy"])["auroc"]
        .mean().round(4).to_string()
    )


if __name__ == "__main__":
    main()
