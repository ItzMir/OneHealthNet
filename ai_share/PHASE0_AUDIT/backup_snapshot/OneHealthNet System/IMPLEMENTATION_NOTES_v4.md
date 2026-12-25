# OneHealthNet v4 — server-backed assessment records

## What this update changes

- Adds `POST /api/assessments`, requiring an authenticated patient and explicit consent.
- Persists consent, assessment input snapshot, field-level answers, numeric measurements, four-seed predictions, Integrated Gradients explanations, evidence-gated retrieval output, recommendation-set trace and an audit event.
- Adds patient-scoped `GET /api/assessments` and `GET /api/assessments/{id}`. A patient cannot retrieve another patient's assessment by guessing an ID.
- Connects the assessment form, results, progress history and evidence-linked recommendations page to the server API.
- Retains the existing `/api/predict` route as a compatibility endpoint; the patient UI no longer calls it.
- Does not modify OneHealth-Net checkpoint files, preprocessing artifacts, model architecture, feature order or the NHANES crosswalk.

## Consent

The form asks for acceptance of `screening-data-v1`. It records purposes, timestamp, account ID and version. This is an initial product consent record, not legal advice or a substitute for a Bangladesh-specific privacy notice, retention policy or legal review.

## Record structure

For each submitted assessment:

- one `consent_records` row;
- one `assessments` row;
- one `assessment_answers` row per supplied field;
- one `patient_measurements` row per supplied numeric clinical measurement with the form's stated unit; rows start as `unverified`;
- one `predictions` row per disease, including its attribution/evidence JSON and limitations;
- one `recommendation_sets` row and zero or more `recommendation_items` linked to evidence source IDs;
- one `audit_logs` row.

No diagnosis, referral, lab order, medication order or clinician approval is created automatically.

## Access control

The new read endpoints scope every record to `PatientProfile.user_id == current_user.id`. The authenticated caller must have an associated patient profile. This batch does not grant CHW/clinician access. Do not expose the local development server publicly.

## No new migration

This batch uses existing tables in Alembic revision `a20e4d114728`. No migration is needed. It is still safe to run `alembic upgrade head` after copying.

## Remaining work

- CHW/clinician assignments and authorization, clinician review queue/actions, and organisation access.
- Server-side document storage, malware scanning and retention/deletion operations.
- PostgreSQL staging and deployment review, encryption-at-rest/managed secrets, backup restoration tests, rate limiting and security assessment.
- Legal/privacy review of consent and retention language before real patient data.
- Clinical review and approved-source ingestion before any test/referral topics can appear.
- Full in-environment browser QA and real checkpoint prediction/Integrated Gradients test using only synthetic data.

## Verification

Run `python -m compileall -q app migrations`, `alembic current`, `python -m app.inspect_database`, and the local API test sequence in `LOCAL_SETUP_v4.md`. Run `npm run build` in `frontend`. The update bundle's tests use synthetic data only.
