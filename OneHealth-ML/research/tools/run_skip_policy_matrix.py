import argparse
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--folds", default="4,6")
    parser.add_argument("--seeds", default="1,2,3")
    parser.add_argument("--out-root", default="runs/skip_policy_matrix")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    folds = [int(x) for x in args.folds.split(",")]
    seeds = [int(x) for x in args.seeds.split(",")]

    if any(f not in (3, 4, 5, 6) for f in folds):
        raise ValueError("Invalid fold.")
    if not seeds or any(s < 1 for s in seeds):
        raise ValueError("Invalid seed.")

    out_root = ROOT / args.out_root
    policies = ("strict", "skipleak")
    models = ("tabular", "rgcn")

    expected_runs = []

    for fold in folds:
        for seed in seeds:
            for policy in policies:
                for model in models:
                    name = f"{model}_{policy}_f{fold}_s{seed}"
                    run_dir = out_root / name

                    if model == "tabular":
                        cmd = [
                            sys.executable,
                            "research/tabular/run_tabular_fold.py",
                            "--fold", str(fold),
                            "--seed", str(seed),
                            "--policy", f"research/policy/policy_{policy}.json",
                            "--out", str(run_dir)
                        ]
                    else:
                        cmd = [
                            sys.executable,
                            "research/graph/run_gnn_fold.py",
                            "--model", "rgcn",
                            "--fold", str(fold),
                            "--seed", str(seed),
                            "--mask-plan", f"research/policy/mask_plan_{policy}.json",
                            "--graph", "real",
                            "--out", str(run_dir)
                        ]

                    expected_runs.append((name, model, policy, fold, seed, run_dir, cmd))

    if args.dry_run:
        for name, model, policy, fold, seed, run_dir, cmd in expected_runs:
            print(" ".join(cmd))
        print(f"\nDRY RUN: {len(expected_runs)} experiments planned.")
        return

    completed = 0

    for name, model, policy, fold, seed, run_dir, cmd in expected_runs:
        result_path = run_dir / "result.json"
        log_path = run_dir / "run.log"

        if result_path.exists():
            result = json.loads(result_path.read_text(encoding="utf-8"))
            expected_policy = policy

            if (
                result.get("model") == model
                and result.get("policy") == expected_policy
                and result.get("fold") == str(fold)
                and result.get("seed") == seed
                and result.get("smoke") is False
                and result.get("eval_set") == f"test_cycle_{fold}"
            ):
                print(f"[RESUME] {name}")
                completed += 1
                continue

            raise RuntimeError(
                f"Existing result does not match expected full run: {result_path}"
            )

        run_dir.mkdir(parents=True, exist_ok=True)
        print(f"\n[START] {name}", flush=True)

        proc = subprocess.run(
            cmd,
            cwd=ROOT,
            capture_output=True,
            text=True
        )

        log_text = proc.stdout + "\n\n===== STDERR =====\n" + proc.stderr
        log_path.write_text(log_text, encoding="utf-8")

        if proc.returncode != 0:
            print(log_text[-12000:])
            raise RuntimeError(
                f"Experiment failed: {name}. See {log_path}"
            )

        if not result_path.exists():
            raise RuntimeError(f"Missing result.json after run: {name}")

        result = json.loads(result_path.read_text(encoding="utf-8"))

        if result.get("smoke") is not False:
            raise RuntimeError(f"Unexpected smoke result: {name}")

        if result.get("policy") != policy:
            raise RuntimeError(f"Policy mismatch: {name}")

        print(f"[DONE] {name}")
        print(
            f"  mean AUROC={result['metrics']['_mean_auroc']:.4f} "
            f"mean AUPRC={result['metrics']['_mean_auprc']:.4f}"
        )
        completed += 1

    # Build paired policy comparisons from the saved run artifacts.
    by_key = {}
    for name, model, policy, fold, seed, run_dir, cmd in expected_runs:
        result_path = run_dir / "result.json"
        if not result_path.exists():
            raise RuntimeError(f"Missing result: {result_path}")

        result = json.loads(result_path.read_text(encoding="utf-8"))
        by_key[(model, policy, fold, seed)] = result

    paired = []

    for model in models:
        for fold in folds:
            for seed in seeds:
                strict = by_key[(model, "strict", fold, seed)]["metrics"]
                skipleak = by_key[(model, "skipleak", fold, seed)]["metrics"]

                for disease in strict:
                    if disease.startswith("_"):
                        continue

                    a = strict[disease]
                    b = skipleak[disease]

                    paired.append({
                        "model": model,
                        "fold": fold,
                        "seed": seed,
                        "disease": disease,
                        "strict_auroc": a["auroc"],
                        "skipleak_auroc": b["auroc"],
                        "delta_auroc": b["auroc"] - a["auroc"],
                        "strict_auprc": a["auprc"],
                        "skipleak_auprc": b["auprc"],
                        "delta_auprc": b["auprc"] - a["auprc"],
                        "strict_n": a["n"],
                        "skipleak_n": b["n"]
                    })

                paired.append({
                    "model": model,
                    "fold": fold,
                    "seed": seed,
                    "disease": "MEAN",
                    "strict_auroc": strict["_mean_auroc"],
                    "skipleak_auroc": skipleak["_mean_auroc"],
                    "delta_auroc": (
                        skipleak["_mean_auroc"] - strict["_mean_auroc"]
                    ),
                    "strict_auprc": strict["_mean_auprc"],
                    "skipleak_auprc": skipleak["_mean_auprc"],
                    "delta_auprc": (
                        skipleak["_mean_auprc"] - strict["_mean_auprc"]
                    ),
                    "strict_n": None,
                    "skipleak_n": None
                })

    paired_dir = ROOT / "research/results/skip_policy_matrix"
    paired_dir.mkdir(parents=True, exist_ok=True)

    paired_path = paired_dir / "paired_policy_differences.csv"
    pd.DataFrame(paired).to_csv(paired_path, index=False)

    manifest = {
        "experiment": "matched_skip_policy_matrix",
        "folds": folds,
        "seeds": seeds,
        "models": list(models),
        "policies": list(policies),
        "runs_expected": len(expected_runs),
        "runs_completed_or_resumed": completed,
        "paired_results": str(paired_path),
        "external_cohort_used": False
    }

    (paired_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n",
        encoding="utf-8"
    )

    print("\nALL EXPERIMENTS COMPLETED")
    print("Paired results:", paired_path)
    print(pd.DataFrame(paired).query("disease == 'MEAN'").to_string(index=False))


if __name__ == "__main__":
    main()
