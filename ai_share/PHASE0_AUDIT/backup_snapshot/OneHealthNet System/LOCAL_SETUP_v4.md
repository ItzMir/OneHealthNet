# OneHealthNet v4 local update and verification

1. Stop backend and frontend terminals with `Ctrl+C`.
2. Back up the project directory. Extract this ZIP and overlay its `.gitignore` and `OneHealthNet System` contents into `C:\Mir\OneHealthNet`. Merge folders and replace matching files. Do not overwrite either `.env` file, delete the SQLite database, or delete model artifacts.
3. In PowerShell 1, start the backend:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
cd "C:\Mir\OneHealthNet\OneHealthNet System\backend"
.\.venv\Scripts\Activate.ps1
python -m compileall -q app migrations tests
python -m unittest tests.test_assessment_persistence -v
alembic current
alembic upgrade head
cd ..
.\start-backend.ps1
```

4. In PowerShell 2, start the frontend:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
cd "C:\Mir\OneHealthNet\OneHealthNet System\frontend"
npm run build
npm run dev
```

5. In PowerShell 3, check the API and database:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health
Invoke-RestMethod http://127.0.0.1:8000/api/health/model
cd "C:\Mir\OneHealthNet\OneHealthNet System\backend"
.\.venv\Scripts\python.exe -m app.inspect_database
```

6. Sign in as a verified patient, open Assessment, enter synthetic values, reach the final step, read and tick the consent checkbox, then submit. Wait for the workflow modal to finish and choose Continue to Results.
7. Open Swagger at `http://127.0.0.1:8000/docs`. Use the authenticated browser session's access token if testing from Swagger. Verify `GET /api/assessments` shows the new record and `GET /api/assessments/{id}` returns your own snapshot and predictions. Do not copy tokens into chat.
8. Check DB Browser for SQLite: `assessments`, `consent_records`, `assessment_answers`, `patient_measurements`, `predictions`, `recommendation_sets`, `recommendation_items`, and `audit_logs` should have new rows. Only use synthetic data.

## Expected behavior

- If model inference fails, no consent or assessment row is written.
- If consent is not accepted, the API rejects the submission.
- If database persistence fails, the transaction rolls back; no partial assessment is committed.
- If the attribution or evidence retrieval stage fails, the estimate can still be saved but no attribution-driven suggestions are generated.
- If no approved rules and excerpts exist, the response says no approved evidence is available. This is expected until content is curated and reviewed.
- Server assessment history belongs to the account and is not localStorage. Preparation checklist items remain account-partitioned browser-local data and are not clinical orders.

## Local-only safety

Use synthetic data only. Do not open a public tunnel. SQLite does not provide the operational safeguards needed for a multi-user production deployment by itself.
