# OneHealth-ML — Gate experiment pre-registration

**Written before running the gate experiment.**
Date written: 2026-11-09
Commit reference (schema hash): d1b6e723baa8d0c5
Policy: research/policy/policy_strict.json

## Purpose

Test three questions:
1. Is the diabetes leak fixed by the strict mask policy?
2. Does the real clinical KG beat a degree-preserving shuffled KG?
3. Does the GNN match or beat the matched tabular model?

## Decision rules (fixed before seeing results)

### G1 — Sanity gate (blocks everything else)

Full R-GCN, fold 6 (train cycles 0–5, test cycle 6), seed 1, strict policy.

- **PASS**: diabetes AUROC ∈ [0.80, 0.93]
- **FAIL (leak persists)**: diabetes AUROC > 0.93 → investigate before running any further cells
- **FAIL (broken)**: diabetes AUROC < 0.80 → investigate training script

If G1 fails, do not interpret cells 5–7. Fix and re-run.

### G2 — Graph structure test

Real graph vs degree-preserving shuffled graph.
Configuration: R-GCN, folds {4, 6}, seeds {1, 2, 3}, strict policy → 6 paired runs.

- **PASS**: real > shuffled in ≥ 5 of 6 paired runs **AND** mean difference ≥ +0.003 mean AUROC
- **WEAK**: real > shuffled in ≥ 5 of 6 runs but mean difference < +0.003
- **FAIL**: real does not beat shuffled in ≥ 5 of 6 runs

If G2 FAILs or is WEAK: the KG's *structure* is not the accuracy lever.
The KG remains valuable as a provenance/audit tool for Paper 1.
Future effort goes to tabular levers (numeric embeddings, missing-indicators,
derived features auto-masked via the graph, pre-training), not more graph work.

### G3 — Comparison to matched tabular model

GNN (R-GCN, real graph) vs matched tabular transformer (same policy, same folds, same seeds).

- **GNN better**: beats tabular in ≥ 5 of 6 paired runs **AND** mean difference ≥ +0.003
- **Equivalent**: mean difference ∈ [-0.003, +0.003] OR no consistent winner across paired runs
- **Tabular better**: tabular beats GNN in ≥ 5 of 6 paired runs **AND** mean difference ≥ +0.003

If G3 shows "GNN better" — the graph branch has an accuracy claim. Extend to HGT.

If G3 shows "Equivalent" — the KG's value is provenance/interpretability, not accuracy. Report that honestly.

If G3 shows "Tabular better" — investigate before concluding. At minimum, this means the KG branch is not the answer for accuracy.

## Fold definitions

Forward-chaining, seed 42, val_frac 0.15:

| Fold | Test cycle | Test years | Train cycles |
|---|---|---|---|
| 3 | 3 | 2013–2014 | 0, 1, 2 |
| 4 | 4 | 2015–2016 | 0, 1, 2, 3 |
| 5 | 5 | 2017–2018 | 0, 1, 2, 3, 4 |
| 6 | 6 | (as used above) | 0, 1, 2, 3, 4, 5 |

## External cohort (2021–2023)

**Used once, at the very end, for the final chosen configuration only.**
Not a fold, not a dev tool. If we retrain-and-compare on the external cohort,
we burn its value as an independent test set.

Command (final eval only):
`python research/graph/run_gnn_fold.py --fold final --eval-external ...`

## Metrics to report

Per disease and mean:
- AUROC (primary)
- AUPRC (imbalance-aware)
- Brier score (calibration)
- 95% CIs via paired bootstrap (n=1000)

Between-model comparisons:
- Paired differences per (fold, seed)
- Wilcoxon signed-rank test on paired differences
- Report mean difference and its 95% CI

## What we will NOT do

- Tune hyperparameters on the external cohort
- Report external metrics for configurations that were not the single, final frozen choice
- Report "improvements" smaller than 0.003 mean AUROC without acknowledging that at n=3,425 external / ~15K internal, this is within seed-to-seed noise
- Claim the KG helps if G2 (shuffled-graph control) fails, regardless of G3

## Post-hoc additions allowed

Any analysis added *after* seeing gate results will be tagged as exploratory
and reported separately from the pre-registered analysis.

---
*This file is committed to git before the gate experiment runs. Any subsequent
edits to the decision rules must be recorded here with a timestamp and
justification, and the original rules must remain visible.*