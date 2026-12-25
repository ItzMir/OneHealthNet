# OneHealthNet v5 — Clinical RAG and SHAP foundations

## Included
- Hybrid multilingual E5 + TF-IDF RRF retrieval over excerpt IDs linked to a clinician-approved rule. TF-IDF fallback is explicit.
- Fail-closed patient eligibility AST over the declared `HealthInput` fields, plus model attribution trigger gates. A rule cannot match on risk band or attribution alone.
- Source reuse-permission gate (`reuse_permission_status`, `permission_reference`) and migration defaults legacy sources to `pending_verification`.
- Rights-gated PDF text-layer importer; no OCR; chunks remain pending review; no auto-generated clinical rules.
- Manual rules importer/approval workflow enforces clinical eligibility conditions and requires a clinician to approve excerpts/rules.
- Optional SHAP GradientExplainer using separate per-seed standardized training backgrounds; Integrated Gradients remains default and fallback.
- Clinical source register documenting candidate sources and rights/currency caveats.

## Deliberately not included
- No medical guideline excerpts or recommendation rules have been preloaded.
- No autonomous LLM-generated test orders, referrals, diagnosis or medication instructions.
- No unsupported commercial reuse of DGHS guideline text.
- No use of Bangladesh survey/external test records as a SHAP background for the NHANES-trained model.
- No PostgreSQL migration/security/backup deployment work in this batch; user prioritized clinical RAG and SHAP first.

## Model integrity
The v5 bundle does not replace `ml_service.py`, `onehealthnet.py`, `nhanes_crosswalk.py`, `diseases_meta.py`, model checkpoints, scalers, imputers or feature-order artifacts. Attribution methods consume the existing service and never update model parameters.

## Verification performed in the build environment
- Python compileall for bundled backend app, migrations and tests.
- Alembic upgrade from the original revision to v5 on a fresh temporary SQLite database; confirmed 37 tables and expected four added columns.
- Unit tests for patient rule grammar, clinical missingness/eligibility, unknown field/operator rejection and attribution trigger matching.
- Full integration tests on the user's actual four model artifacts and browser/Node frontend build remain local verification tasks.
