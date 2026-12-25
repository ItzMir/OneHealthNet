# OneHealthNet Bangladesh 2022 — VS Code quickstart

## Intended local folder layout

```text
C:\Mir\OneHealthNet\
  OneHealth-ML\
    scripts\bangladesh\
      bdhs2022_prepare_training_v2.py
      bdhs2022_finetune_v2.py
    data\processed\labeled_master_all_cycles.csv
    models\...
  OneHealthNet System\
    backend\artifacts\onehealthnet\
      models\
      scalers\
  DHS-Data\
    Bangladesh\
      working\BD2022\BDPR81FL.DTA
      processed\BD2022_TRAINING_PREP_V2\
        BD2022_adult_biomarker_candidates_LOCAL.csv
        BD2022_aggregate_label_summary.csv
        BD2022_predictor_profile.csv
        BD2022_PREPARATION_NOTES.txt
```

The DTA and participant-level CSV must remain local and must not be committed to Git or uploaded to a cloud notebook unless the relevant data-use agreement permits it.

## 1. Python environment (VS Code terminal)

```powershell
cd "C:\Mir\OneHealthNet\OneHealth-ML"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install numpy pandas pyreadstat scikit-learn joblib torch
```

Select `.venv\Scripts\python.exe` with `Ctrl+Shift+P` → `Python: Select Interpreter`.

## 2. Rebuild Bangladesh candidates with the corrected fasting-date match

```powershell
$root = "C:\Mir\OneHealthNet"
python "$root\OneHealth-ML\scripts\bangladesh\bdhs2022_prepare_training_v2.py" `
  "$root\DHS-Data\Bangladesh\working\BD2022\BDPR81FL.DTA" `
  --out "$root\DHS-Data\Bangladesh\processed\BD2022_TRAINING_PREP_V2"
```

The v2 preparation script matches the fasting response to the appointment date that corresponds to the actual glucose-test date. It deliberately leaves fasting status unknown when the appointment cannot be matched. This corrects v1's unsafe assumption that any one of the three appointment flags could establish fasting status for the test.

Check aggregate-only summaries:

```powershell
$prep = "$root\DHS-Data\Bangladesh\processed\BD2022_TRAINING_PREP_V2"
Get-Content "$prep\BD2022_aggregate_label_summary.csv"
Get-Content "$prep\BD2022_predictor_profile.csv"
Get-Content "$prep\BD2022_PREPARATION_NOTES.txt"
```

Check units before training. Expected plausible ranges: age in years, sex codes 1/2, weight kg, height cm, BMI kg/m². If the profile shows implausible scales, stop and inspect the raw coding; do not proceed.

## 3. Fine-tune the pretrained model (local first)

```powershell
$root = "C:\Mir\OneHealthNet"
$web = "$root\OneHealthNet System"
$ml = "$root\OneHealth-ML"
$bd = "$root\DHS-Data\Bangladesh\processed\BD2022_TRAINING_PREP_V2\BD2022_adult_biomarker_candidates_LOCAL.csv"

python "$ml\scripts\bangladesh\bdhs2022_finetune_v2.py" `
  --web-root "$web" `
  --ml-root "$ml" `
  --bd-csv "$bd" `
  --epochs 12 `
  --patience 4 `
  --batch-size 256 `
  --device auto `
  --unfreeze-shared
```

This creates a five-input research model using the five directly compatible features (age, sex, weight, height, BMI). It slices the matching pretrained tokenizer parameters and the corresponding columns of the original 104-feature NHANES imputers/scalers; it does not feed 99 fabricated/missing DHS features to v3. It fine-tunes only diabetes and hypertension outputs. The rest of the seven-disease outputs are not validated for this reduced input.

Outputs are written to:

```text
OneHealth-ML\outputs\bangladesh\BDHS2022_5feature_transfer\
```

The script reads the original four checkpoint files and writes new checkpoint files under `OneHealth-ML\outputs`. It does not overwrite the original v3 deployment files. It compares the pretrained five-feature transfer baseline against the Bangladesh-fine-tuned model on a PSU-held-out test split.

## 4. Keep local outputs out of Git

Add to `OneHealth-ML\.gitignore`:

```gitignore
# Restricted DHS participant data
*.dta
*.DTA
*LOCAL.csv

# Local Bangladesh experiments and model outputs
outputs/bangladesh/
```

## Important interpretation

- The five-feature experiment is a transfer-learning research candidate, not a validated screening model and not a drop-in replacement for the current 104-input API.
- Only diabetes and hypertension are trained/evaluated. Do not use the other five output heads.
- It uses survey-derived proxy labels; it does not establish confirmed clinical diagnoses.
- No survey weights are applied to predictive training; the household weight is not assumed to be a validated BP/glucose subsample weight.
- Do not upload DHS microdata to Kaggle or other cloud services, and do not commercially deploy derived weights, unless the data provider's terms explicitly allow it.
