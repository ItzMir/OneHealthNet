"""
Collect result.json files from many runs and print mean +/- SD tables and paired differences.

  python aggregate_results.py --runs runs --out summary.csv [--ref "gnn|real|strict"]

config id = "<model>|<graph>|<policy>". Each result.json comes from run_gnn_fold.py / run_tabular_fold.py.
Headline number = mean over folds of (mean over seeds of mean-AUROC). The SD is across (fold, seed) runs.
Paired difference = per (fold, seed) difference in mean AUROC vs the reference config.
"""
import argparse, glob, json, os
import numpy as np
import pandas as pd


def load(runs):
    rows = []
    for p in glob.glob(os.path.join(runs, "**", "result.json"), recursive=True):
        r = json.load(open(p)); m = r["metrics"]
        row = {"config": f"{r['model']}|{r['graph']}|{r['policy']}", "fold": str(r["fold"]), "seed": r["seed"],
               "mean_auroc": m["_mean_auroc"], "mean_auprc": m["_mean_auprc"]}
        row.update({k: v["auroc"] for k, v in m.items() if not k.startswith("_")})
        rows.append(row)
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", required=True); ap.add_argument("--out", default="summary.csv")
    ap.add_argument("--ref", default=None)
    a = ap.parse_args()
    df = load(a.runs)
    if df.empty:
        raise SystemExit("no result.json found")
    dis = [c for c in df.columns if c.startswith("D_")]
    per_fold = df.groupby(["config", "fold"])[["mean_auroc", "mean_auprc"] + dis].mean().reset_index()
    summ = per_fold.groupby("config")[["mean_auroc", "mean_auprc"] + dis].mean()
    summ["sd_across_runs"] = df.groupby("config")["mean_auroc"].std()
    summ["n_runs"] = df.groupby("config").size()
    summ["n_folds"] = df.groupby("config")["fold"].nunique()
    summ = summ.sort_values("mean_auroc", ascending=False)
    summ.round(4).to_csv(a.out)
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
    print(summ.round(4).to_string())
    if a.ref:
        base = df[df.config == a.ref].set_index(["fold", "seed"])["mean_auroc"]
        print(f"\nPaired difference in mean AUROC vs {a.ref} (per fold,seed):")
        for c in summ.index:
            if c == a.ref:
                continue
            o = df[df.config == c].set_index(["fold", "seed"])["mean_auroc"]
            j = o.index.intersection(base.index)
            if len(j):
                d = (o.loc[j] - base.loc[j])
                print(f"  {c:40s} diff={d.mean():+.4f}  sd={d.std():.4f}  n={len(d)}  wins={(d>0).sum()}/{len(d)}")


if __name__ == "__main__":
    main()
