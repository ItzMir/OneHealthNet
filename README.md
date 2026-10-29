# OneHealth-ML Web System — OneHealth-Net Integration

This package keeps the original OneHealth-ML Vue 3 interface and FastAPI API, but replaces the old seven-model sklearn backend with the **current deployed OneHealth-Net v3 four-seed ensemble** from the latest project version.

## What changed

The old web app expected seven independent `.pkl` classifiers. The current project instead deploys one shared multi-task transformer architecture (`OneHealthNetV3`) trained with four seeds:

- seed 42: `onehealth_net_v3_leakfix.pt`
- seed 123: `onehealth_v3_seed123.pt`
- seed 456: `onehealth_v3_seed456.pt`
- seed 789: `onehealth_v3_seed789.pt`

At prediction time, each seed uses its own saved median imputer and StandardScaler. The four **probability vectors are averaged**, matching the final deployment decision in the current model notebook.

## Project layout

```text
onehealth-ml-onehealthnet/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── ml_service.py          # OneHealth-Net inference bridge
│   │   ├── onehealthnet.py        # exact v3 model architecture
│   │   ├── nhanes_crosswalk.py    # old form → 104 raw NHANES features
│   │   └── ...                    # original metadata/document extraction
│   ├── artifacts/onehealthnet/
│   │   ├── models/
│   │   ├── scalers/
│   │   └── leakage_map.json
│   ├── requirements.txt
│   └── test_onehealthnet.py
└── frontend/                      # original Vue 3 interface
```

## Current model input

OneHealth-Net uses the project's canonical **104-feature union** in `backend/artifacts/onehealthnet/models/kg_feature_order.json`.

The old UI still collects friendly fields such as `age`, `bmi`, `systolic_bp`, `hba1c`, and `creatinine`. `nhanes_crosswalk.py` maps the representable fields to the raw NHANES codes expected by the neural model. Missing raw features are left as `NaN` and are filled by the **seed-specific training-time median imputers** before scaling.

That means you do **not** need to redesign the old assessment pages just to use OneHealth-Net.

## Important leakage behavior

The current model has a disease-specific leakage mask. A feature may be entered by the user but still be hidden from the corresponding disease head when that feature would define or directly reveal the target label. This is intentional and preserves the leakage-audited research design.

## Run the backend

Use Python 3.11 or another version compatible with the installed PyTorch build.

```bash
cd backend
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS/Linux
# source .venv/bin/activate

pip install -r requirements.txt
python test_onehealthnet.py
uvicorn app.main:app --reload --port 8000
```

The API will be available at `http://localhost:8000` and Swagger docs at `http://localhost:8000/docs`.

## Run the frontend

```bash
cd frontend
npm install
npm run dev
```

For Windows PowerShell, the project also includes `start-backend.ps1` and `start-frontend.ps1`. Run them from the extracted `onehealth-ml-onehealthnet` folder in separate terminals.

The assessment request intentionally does **not** fall back to mock predictions. If FastAPI is unavailable, the analysis popup reports the backend error instead of presenting sample model results as real output.

The Vite dev server proxies `/api/*` to `http://localhost:8000`, so start the backend first.

## API contract retained

The original UI can continue calling:

- `GET /api/health`
- `GET /api/diseases`
- `GET /api/diseases/{id}`
- `GET /api/research/metrics`
- `POST /api/predict`
- `POST /api/extract-document`

The response format of `/api/predict` is unchanged from the old frontend's expectations: `results` contains one result per disease with `risk`, `level`, `top_factors`, and `recommendations`, plus an `imputed_fields` list.

## Model metrics shown in the Research page

The integrated app uses the final four-seed ensemble's **external NHANES 2021–2023 validation** metrics:

| Disease | AUROC | AUPRC |
|---|---:|---:|
| Diabetes | 0.8691 | 0.6361 |
| Hypertension | 0.7986 | 0.8202 |
| CKD | 0.8832 | 0.5880 |
| Dyslipidemia | 0.7113 | 0.7669 |
| CVD | 0.8473 | 0.4469 |
| Metabolic Syndrome | 0.8507 | 0.7006 |
| Liver Disease | 0.8252 | 0.4492 |

These are external-validation model metrics, not a claim that the model is clinically validated or approved for diagnosis.

## Explanations in the web UI

The old UI expects `top_factors`. OneHealth-Net does not have the old sklearn feature-importance JSON, so the integrated backend uses a **gradient × standardized-input sensitivity signal** from the seed-42 model to provide a lightweight per-assessment factor list. It is explicitly not treated as a causal explanation or a SHAP value.

## Document upload

The original prescription/lab-report upload feature is preserved. It still extracts fields into the same friendly form field names before the user reviews them. The current model then consumes those values through the crosswalk and its training-time imputers.

## OneHealthNet live workflow popup

When the user clicks **Analyze my risk** on the final assessment step, the app opens a modal overlay instead of navigating immediately to the results page.

Each stage has an **Extend** button:

1. **Input Vector** — shows the actual friendly-form values mapped into the canonical 104-feature vector.
2. **Disease-Specific Leakage Control** — shows the real per-disease leakage-mask counts and masking rule.
3. **Median Imputation** — shows actual saved per-seed training medians and the imputed values for sample canonical features.
4. **Standard Scaling** — shows the real per-seed mean, scale, and computed z-score for those features.
5. **OneHealthNet Transformer** — shows the real architecture dimensions, attention equations, tensor shapes, and actual logits/probabilities produced by all four checkpoints for the current request.
6. **4-Seed Ensemble** — shows the exact probability arithmetic used to calculate each final disease probability.
7. **Sigmoid + Risk Output** — shows the probability-to-risk mapping and the seven final outputs.

The popup is therefore a visualization layer over the real inference request rather than a prerecorded animation. A small progress animation is used only to make the live processing sequence readable while the backend request is running.
