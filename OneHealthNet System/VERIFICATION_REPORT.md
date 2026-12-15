# OneHealthNet Update v3 — Verification report

This update adds read-only database inspection, four-seed Integrated Gradients explanations, and an evidence-gated clinical guidance retrieval baseline. The existing OneHealth-Net inference modules and model artifacts are not included in this overlay and are not modified by it.

## Checks performed in the build environment

| Check | Result | Notes |
|---|---|---|
| Python compilation | PASS | `app` and `migrations` compile successfully. |
| JavaScript syntax | PASS | All `.js` files in `frontend/src` pass `node --check`. |
| Database inspection command | PASS | Successfully inspected a migrated test SQLite DB without printing row contents. |
| Database schema | PASS | 37 tables observed: 36 application tables plus `alembic_version`; revision `a20e4d114728`. |
| Integrated Gradients helper test | PASS | Synthetic differentiable test model; observed features reported, unmapped features omitted. |
| Rule matching and evidence gate | PASS | Synthetic conditions and approved/unapproved evidence test cases passed. |
| API smoke test | PASS | FastAPI lifespan/database check and public disease endpoint passed against temporary test DB; protected routes returned 401 without a token. |
| Authentication integration test | PASS | Tested in the prior foundation batch: registration, verification, login, profile/settings, refresh rotation and password reset. |
| Vue production build | NOT RUN | This environment could not install the project's existing npm dependencies from the registry. Run `npm run build` in the user's local frontend directory. |
| Real four-checkpoint attribution runtime | NOT VERIFIED HERE | Must be checked locally against the user's original model/checkpoint artifacts. |
| PostgreSQL staging / live SMTP / security review | NOT RUN | Required before production deployment. |

The API smoke tests used temporary stubs for the original ML/document modules when testing FastAPI routing and were removed afterward. Synthetic model tests validate helper behaviour, not the real trained checkpoint's clinical validity or end-to-end attribution runtime.

## Important application boundaries

- The existing inference function still calculates the four-seed mean risk output; this update does not retrain or alter checkpoints, preprocessors, feature order or leakage masks.
- Integrated Gradients reports model-output attribution relative to zero standardized input (the seed-specific training mean after imputation). It is not SHAP and is not causal.
- The rules/RAG baseline returns only clinician-approved definitions with linked, approved, current excerpts. No clinical content is preloaded; patient suggestions remain absent until rights-cleared sources and clinically reviewed rules are added.
- Retrieval is TF-IDF over approved linked excerpts, not multilingual vector search.
- Assessment and prediction rows are not yet saved to the database. Registration, account/profile/settings, auth sessions and audit events are persisted. Browser progress history remains local to the account's browser storage.
- No real patient data should be used until server-side assessment persistence, consent, record ownership, staff access control, protected document storage/scanning, clinical governance and security review are complete.
