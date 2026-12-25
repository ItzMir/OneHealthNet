# OneHealthNet — Local database checks and clinical knowledge workflow

This guide applies to the local development update. Use synthetic test data only.

## 1. Confirm the backend and database

Keep the backend terminal running. In a second PowerShell window:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health | Format-List
Invoke-RestMethod http://127.0.0.1:8000/api/health/model | Format-List
```

The first endpoint should report `status: ok` and `database: connected`. The second loads the actual four OneHealth-Net checkpoints and preprocessing artifacts; it should report `status: ok`, model `OneHealth-Net v3`, four seeds and 104 features. If the model endpoint fails, copy the full traceback; do not retrain or replace the checkpoints.

## 2. Inspect the complete database structure

Open a new PowerShell window and run:

```powershell
cd "C:\Mir\OneHealthNet\OneHealthNet System\backend"
.\.venv\Scripts\Activate.ps1
python -m app.inspect_database
```

The command is read-only. It shows the resolved DB file, migration revision, table names, row counts, column names/types, primary keys and foreign keys. It never prints row contents or personal information.

With the default local setting `DATABASE_URL=sqlite:///./onehealthnet_dev.db`, and when commands are run from the `backend` directory, the file is:

```text
C:\Mir\OneHealthNet\OneHealthNet System\backend\onehealthnet_dev.db
```

If `.env` points elsewhere, use the path printed by the inspector. Do not assume a second terminal is connected to the same DB until the printed URL/path is confirmed.

### Optional graphical inspection

Install DB Browser for SQLite from its official download page: https://sqlitebrowser.org/dl/ . Open the exact `.db` path printed by the inspector. Use **Database Structure** to inspect tables/columns and **Browse Data** to see table rows. Keep this tool read-only for now; do not edit/delete records manually.

## 3. What should have rows at this stage?

After the Alembic migration and bootstrap administrator command, expected records include:

- `alembic_version`: the current migration revision.
- `roles`: five system roles.
- `disease_definitions`: seven model disease catalogue entries.
- `users`, `user_roles`, `user_profiles`, `user_settings`: the bootstrapped administrator and their account metadata.

After a patient uses public registration and verifies email:

- `users`, `user_roles`, `user_profiles`, `user_settings`, `patient_profiles` gain the patient account rows.
- `email_verification_tokens` records the token hash and use/expiry state.
- `audit_logs` records account events.

After login:

- `auth_sessions` records the hashed refresh-token session.
- `audit_logs` records the login event.

The schema also contains `assessments`, `assessment_answers`, `patient_measurements`, `predictions`, `patient_documents` and related clinical workflow tables. **They are not yet written by the current assessment/prediction endpoint.** Do not interpret empty assessment tables as a failed migration. Server-side assessment persistence, explicit consent and patient-record access controls are a separate implementation phase. Progress snapshots are currently browser-local and not server-synced.

## 4. Inspect through the API

Open http://127.0.0.1:8000/docs . Public checks:

- `GET /api/health`
- `GET /api/health/model`

The read-only `GET /api/admin/database/overview` endpoint requires a signed-in `platform_admin` access token. It returns schema metadata and counts only, never patient record contents. `GET /api/clinical-knowledge/status` requires any signed-in account and reports counts of approved/pending sources, excerpts and rules.

## 5. How the explanation-to-evidence workflow works

1. OneHealth-Net calculates its unchanged four-seed mean risk probabilities.
2. Integrated Gradients computes signed per-feature attributions for the same four model outputs and averages the results. The baseline is zero in standardized space (the seed-specific training mean after imputation).
3. Only observed or crosswalk-derived, non-leakage-masked inputs are shown as attributed factors. Imputed/unmapped values are not presented as if the patient supplied them.
4. An approved deterministic recommendation rule may match a disease, risk band and one or more explicit feature codes/directions/attribution thresholds.
5. Only excerpts explicitly linked to that rule, from an approved and currently effective source, are eligible for TF-IDF retrieval.
6. The UI displays clinician-approved discussion topics with excerpts/source/page references. If a rule or approved evidence is missing, no test/referral suggestion is generated.

Attributions are not causal effects. They do not prove that a factor caused the risk score and cannot independently determine which test or specialist is appropriate. The system presents discussion topics, not orders, diagnoses or treatment advice.

## 6. Add clinical documents only after rights and content review

There are no medical guidelines, excerpts or recommendation rules preloaded in this update. The database should report zero approved content until your team intentionally adds and reviews it.

Candidate Bangladesh-first source records to evaluate include the DGHS **National Guideline on Diabetes Mellitus** and **National Guideline on Hypertension**, both listed on the DGHS publications site with publication date 4 January 2024:

- Diabetes: https://dghs.gov.bd/pages/publications/6922d9f081fc96cef9eb46cd
- Hypertension: https://dghs.gov.bd/pages/publications/6922d9c281fc96cef9eb3b3b
- DGHS publications catalogue: https://dghs.gov.bd/pages/publications/

These are candidate references, not pre-approved or automatically reusable content. Before extracting/storing any text, verify the exact document version, current status, copyright/licensing and whether the intended use (including commercial use, excerpts, derived rules and deployment) is permitted. Record the exact license or written permission. Do not paste entire copyrighted books/guidelines into the database; store only the excerpts your organisation is permitted to use, with exact page/section references.

Copy `clinical_knowledge/manifest.example.json` to a new file such as `clinical_knowledge/your_manifest.json`. Fill the `source` details and add short, accurate excerpts that have been rights-cleared. Draft rules go in `recommendations`; an empty list is valid when you are only importing source excerpts.

Import from the backend directory:

```powershell
python -m app.ingest_guidelines .\clinical_knowledge\your_manifest.json
```

Everything is imported as pending review/draft. Nothing becomes visible to patients merely by importing it.

A platform administrator can approve source provenance/licensing after checking rights:

```powershell
python -m app.review_clinical_content --reviewer-email ADMIN-EMAIL --source-code SOURCE-CODE --approve-source
```

A qualified clinician account must be individually verified by your organisation before assigning the clinician role. A platform administrator can assign the role to an existing active, email-verified account:

```powershell
python -m app.grant_staff_role --admin-email ADMIN-EMAIL --target-email CLINICIAN-EMAIL --role clinician
```

The command prompts for the administrator password and explicit confirmation. Then the clinician reviews the excerpts and draft recommendation rules:

```powershell
python -m app.review_clinical_content --reviewer-email CLINICIAN-EMAIL --source-code SOURCE-CODE --approve-excerpts
python -m app.review_clinical_content --reviewer-email CLINICIAN-EMAIL --source-code SOURCE-CODE --approve-recommendations
```

Do not approve a rule unless a clinician has checked its target population, inclusion/exclusion criteria, feature triggers, contraindications, local feasibility, exact evidence links and wording. The CLI is an initial local review control, not a formal clinical governance system or credential verification service.

## 7. Current retrieval limitations

The current retrieval baseline is TF-IDF over explicitly linked approved excerpts. It is transparent and works without sending patient information to an external service, but it is not yet multilingual dense-vector retrieval and does not use Gemini to generate clinical decisions. Do not enable external generative explanation on identifiable health information without consent, privacy/legal review and appropriate contractual safeguards.

Integrated Gradients is implemented now; it is not SHAP. SHAP DeepExplainer may be benchmarked later, but it requires a defensible representative background dataset for the model input space. The current integration avoids inventing a background population or changing model artifacts.

## 8. Safe development checklist

- Use synthetic accounts and synthetic health inputs only.
- Do not expose this development server or SQLite DB publicly.
- Do not upload real patient reports; document storage and malware scanning are not implemented.
- Do not treat current risk estimates or attributions as a diagnosis or causal explanation.
- Do not expect assessments/predictions to be saved server-side yet.
- Keep `onehealthnet_dev.db` out of Git and do not commit secrets or patient data.
