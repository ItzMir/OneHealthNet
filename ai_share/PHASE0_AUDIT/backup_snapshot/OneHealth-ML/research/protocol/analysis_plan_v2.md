# OneHealth-ML — Analysis Plan v2

Date: 2026-11-27
Parent protocol: analysis_plan.md
Schema hash: d1b6e723baa8d0c5

## Purpose

Quantify how NHANES diabetes questionnaire skip-pattern variables affect
measured predictive performance in the matched OneHealth-Net tabular and
heterogeneous graph pipelines.

## Previous development analysis

A preliminary HistGradientBoostingClassifier positive-control experiment
was run on folds 4 and 6, seed 42. It is a development diagnostic, not the
final matched baseline study.

The observed diabetes AUROC was:
- Fold 4: strict 0.8595; skip-leak 0.9408
- Fold 6: strict 0.8757; skip-leak 0.9458

These results motivate the matched neural-model experiment below.

## Primary experiment

Models:
1. OneHealth-Net tabular transformer
2. R-GCN heterogeneous graph model, real graph

Policies:
1. strict: existing strict disease-specific leakage masks
2. skipleak: identical to strict except DID040, DIQ080 and DIQ160 are
   deliberately unmasked for diabetes

Folds: 4 and 6
Seeds: 1, 2 and 3
Total configurations: 24 model-policy-fold-seed runs.

All runs use the existing shared fold loader and training code. The same
participants, temporal split, train-only preprocessing, model settings,
and seed are used within every matched strict/skip-leak pair.

## Outcomes

Primary:
- Diabetes AUROC under strict and skip-leak policies.
- Paired AUROC difference (skip-leak minus strict) for each model, fold,
  and seed.

Secondary:
- Per-disease AUROC and AUPRC.
- Mean AUROC and AUPRC across diseases.
- Paired policy differences for all seven diseases.

The six fold-seed pairs per architecture are descriptive evidence. They
will not be treated as a large independent sample or as proof of
statistical significance.

## Interpretation

The skip-leak policy is a deliberate positive control, not a deployable
model configuration.

A rise in diabetes performance under this policy demonstrates sensitivity
to the questionnaire variables. It does not alone isolate the contribution
of observed values from missingness indicators; the separate skip-pattern
audit quantifies the association between missingness and labels.

No predictive-performance claim is made from CPU smoke tests.

## Data handling

The 2021-2023 NHANES cohort is not used in this experiment. It has already
been consulted during project development and must not be described as an
untouched independent test set.

The existing analysis_plan.md remains unchanged. This file supplements it
and does not replace its original G1/G2/G3 decision rules.

## Exploratory status

The preliminary GBDT positive-control analysis is recorded as development
evidence. The 24 matched neural-model runs are the pre-specified experiment
under this version of the plan.

