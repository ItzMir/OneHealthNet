"""
Skip-pattern (missingness) leakage audit.

NHANES questionnaires have skip logic: some items are asked ONLY of people who gave a
particular earlier answer (e.g. diabetes-duration is asked only of people told they have
diabetes). Whether such a feature is MISSING can therefore reveal a label, even if the
feature's value is masked. Models with missing-indicators (the GNN) read it directly;
median-imputed models can recover it from the constant imputed value.

For every (disease, feature) we compute the AUROC of the missingness indicator as a score
for the label (labelled rows only). 0.5 = uninformative; far from 0.5 either way = leak risk.

Usage:
  python skip_pattern_audit.py --phase2 data/graph/phase2 --out skip_pattern_audit.csv [--min-dev 0.15]
"""
import argparse, json, csv
import numpy as np
from sklearn.metrics import roc_auc_score


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase2", required=True)
    ap.add_argument("--out", default="skip_pattern_audit.csv")
    ap.add_argument("--min-dev", type=float, default=0.15, help="report |AUROC-0.5| >= this")
    a = ap.parse_args()
    B = a.phase2.rstrip("/") + "/"
    M = np.load(B + "feature_missing.npy")
    Y = np.load(B + "labels.npy")
    YP = np.load(B + "labels_present.npy").astype(bool)
    ni = json.load(open(B + "schema/node_index.json"))
    feats = [k for k, _ in sorted(ni["feature"].items(), key=lambda kv: kv[1])]
    dis = [k for k, _ in sorted(ni["disease"].items(), key=lambda kv: kv[1])]
    rows = []
    for di, d in enumerate(dis):
        m = YP[:, di]
        y = Y[m, di]
        for fi, f in enumerate(feats):
            s = M[m, fi].astype(float)
            if s.std() == 0 or len(np.unique(y)) < 2:
                continue
            auc = roc_auc_score(y, s)
            rows.append([d, f, round(auc, 4), round(abs(auc - 0.5), 4),
                         round(float(s.mean()), 3),
                         round(float(y[s == 1].mean()), 3) if (s == 1).any() else "",
                         round(float(y[s == 0].mean()), 3) if (s == 0).any() else ""])
    rows.sort(key=lambda r: -r[3])
    with open(a.out, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["disease", "feature", "missingness_auroc", "abs_dev", "frac_missing",
                    "prevalence_if_missing", "prevalence_if_present"])
        w.writerows(rows)
    print(f"{'disease':22s} {'feature':10s} AUROC  frac_miss  prev|miss  prev|present")
    for r in rows:
        if r[3] >= a.min_dev:
            print(f"{r[0]:22s} {r[1]:10s} {r[2]:.3f}  {r[4]:.3f}      {r[5]}      {r[6]}")
    print(f"\nwritten: {a.out}")


if __name__ == "__main__":
    main()
