# OneHealthNet — Stage 2 one-run NHANES / BDHS 2022 harmonisation

## Purpose

This package performs one-run, deterministic harmonisation of all valid overlaps supported by the current BDHS 2022 recode files while preserving the exact 104-feature OneHealthNet schema. It is designed to eliminate manual row-by-row mapping work; it deliberately refuses to invent data for measurements BDHS did not collect.

It:
- uses the deployed `kg_feature_order.json` as the only canonical feature order;
- starts from BDHS PR person records in the BP / glucose selected adult subsample;
- joins selected HR household fields by `hhid`;
- left-joins selected IR respondent fields by `(v001, v002, v003)` to PR `(hv001, hv002, hvidx)`;
- refuses duplicate or invalid join keys;
- creates all 104 canonical BDHS input columns, plus `observed__` masks;
- maps measured anthropometry, three systolic / diastolic readings, age, sex, household size, fasting-confirmed plasma glucose, and marital status only when its runtime value labels can be completely translated;
- keeps arm circumference and other extra Bangladesh variables in separate auxiliary columns where their exact equivalence is not established;
- recreates the four BDHS survey-derived diabetes / hypertension labels used by the reviewed V4 preparation;
- combines the NHANES and BDHS cohorts in one local stack while retaining cohort-specific target columns;
- writes a crosswalk, coverage report, merge audit, label audit and notes.

## Important limitation

This does **not** claim that BDHS measures all 104 NHANES features. The 104 columns are retained in the output schema, but variables with no comparable Bangladesh measurement remain missing and their `observed__` flags remain zero. This is the correct representation of unavailable data; it is not a reduction of the model schema.

Current mapping candidates include:
- age, sex, household size;
- measured height, weight and BMI;
- three systolic and three diastolic BP readings;
- fasting-confirmed plasma glucose (only where fasting is confirmed by matching the glucose-test date to its appointment date);
- marital status, but only if the original BDHS Stata value labels support a complete semantic crosswalk to the NHANES category codes.

Arm circumference is retained as an auxiliary candidate and is not automatically mapped to NHANES mid-arm circumference because the measurement site / protocol is not confirmed in this metadata.

HbA1c, serum creatinine, urinary albumin / creatinine, lipid analytes, liver enzymes, and several detailed lifestyle questionnaire measures are not represented as comparable observations in the current BDHS metadata. Their canonical columns remain missing for BDHS.

## Files expected

- Extracted BDHS 2022 files beneath the `--bdhs-root` directory, including:
  - `BDPR81FL.DTA`
  - `BDHR81FL.DTA`
  - `BDIR81FL.DTA`
- NHANES master:
  `OneHealth-ML\data\processed\labeled_master_all_cycles.csv`
- Canonical feature order:
  `OneHealthNet System\backend\artifacts\onehealthnet\models\kg_feature_order.json`

BR / KR / GR / NR / VA / FW are not directly joined into the adult person table. They contain repeated birth, child or pregnancy records, verbal-autopsy records or fieldworker metadata; directly joining them would risk multiplying one adult into multiple model rows or adding variables that do not describe that adult's current screening state.

## Windows PowerShell execution

First, put the script here:

`C:\Mir\OneHealthNet\OneHealth-ML\scripts\bangladesh\onehealthnet_bdhs_nhanes_harmonize_oneshot.py`

Then run:

```powershell
$root = "C:\Mir\OneHealthNet"
$ml = "$root\OneHealth-ML"
$web = "$root\OneHealthNet System"
$bdRoot = "$root\DHS-Data\Bangladesh"
$full = "$bdRoot\working\BD2022_FULL"
$out = "$bdRoot\processed\BD2022_FULL104_ONESHOT"
$script = "$ml\scripts\bangladesh\onehealthnet_bdhs_nhanes_harmonize_oneshot.py"
$nhanes = "$ml\data\processed\labeled_master_all_cycles.csv"
$featureOrder = "$web\backend\artifacts\onehealthnet\models\kg_feature_order.json"

New-Item -ItemType Directory -Force -Path (Split-Path $script) | Out-Null
New-Item -ItemType Directory -Force -Path $out | Out-Null

& "$ml\.venv\Scripts\python.exe" -m pip install --upgrade pandas numpy pyreadstat

& "$ml\.venv\Scripts\python.exe" $script `
    --bdhs-root $full `
    --nhanes-csv $nhanes `
    --feature-order-json $featureOrder `
    --out $out
```

Do not run with the 12-feature transfer script. This is a separate preparation pipeline and writes to a new directory. It does not change deployed model files or checkpoints.

## Expected output files

- `NHANES_BDHS2022_FULL104_HARMONIZED_LOCAL.csv` — combined participant-level modeling stack; keep private.
- `BDHS2022_FULL104_FINAL_CROSSWALK.csv` — 104 rows, one per canonical feature, with mapping decision and rationale.
- `BDHS2022_FULL104_FINAL_COVERAGE.csv` — per-feature nonmissing counts and missingness by cohort.
- `BDHS2022_FULL104_MERGE_AUDIT.csv` — record counts and HR / IR matching rates.
- `BDHS2022_FULL104_LABEL_AUDIT.csv` — aggregate-only label counts.
- `BDHS2022_FEATURE_EXPANSION_CANDIDATES.csv` — Bangladesh-only candidates not automatically included in the 104 input schema.
- `BDHS2022_FULL104_HARMONIZATION_NOTES.txt` — mapping decisions and limitations.
- `BDHS2022_FULL104_HARMONIZATION_REPORT.json` — compact run summary.

## Critical next step

Do **not** train the existing 104-feature model on this stack yet. The current model does not automatically consume the new `observed__` indicators. The next engineering step is to implement availability-mask-aware input processing and test it against an identical locked split. Keep the seven disease heads in the architecture, but only train / evaluate disease heads for which the relevant cohort has a defensible target definition.

The NHANES and BDHS target columns are deliberately separate. Do not collapse them into one shared target until the clinical definitions have been reviewed and shown to be comparable.

## Survey design and permissions

- `hv005`, `hv028` and women's `v005` are retained only as candidate weights; the script does not select a biomarker-sub-sample weight or apply survey weights automatically.
- PSU and stratum fields are retained for group-aware evaluation.
- Keep the participant-level stack local/private. Do not upload it to Kaggle or another cloud service until the applicable data permissions explicitly allow commercial model development and third-party cloud processing.
- This is a research data-preparation artifact, not a clinically validated diagnostic model.
