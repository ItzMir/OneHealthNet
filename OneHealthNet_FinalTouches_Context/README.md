# OneHealthNet System — product foundation update

This update keeps the existing Vue 3 + FastAPI application and adds the first persistent product foundation: a relational patient/account database, email-verified patient accounts, rotating login sessions, password reset/change, profile and settings APIs, audit events, and a database schema for the wider care workflow.

## What is included

### Backend

- SQLAlchemy 2.x relational models and Alembic migrations.
- PostgreSQL-ready database configuration; SQLite is used only for local development.
- 36 application tables covering accounts, roles, profiles, patient records, consent, organisations, care-team assignments, assessments, structured answers, measurements, predictions, uploaded-document metadata, extracted fields, diagnoses, medications, allergies, clinician reviews, guideline sources/excerpts, recommendation definitions and outputs, encounters, referrals, follow-ups, notifications, sessions and audit logs.
- Patient self-registration only. The public registration form cannot grant CHW, clinician or administrator roles.
- Email verification and password-reset email delivery through configurable SMTP.
- Development-only verification/reset links when `DEV_SHOW_AUTH_LINKS=true` and SMTP is not configured. This must be false in production.
- Argon2id password hashing, short-lived access tokens, rotating opaque refresh tokens stored as hashes, HttpOnly refresh cookies, CSRF double-submit checks and session revocation.
- Profile, settings and password-change endpoints.
- The existing OneHealth-Net v3 inference service and model artifacts are left unchanged.

### Frontend

- OneHealthNet product branding replaces the previous OneHealth-ML presentation in the shell, navigation and landing page.
- Register, sign-in, email verification, forgot-password and reset-password screens.
- Profile and account-settings screens.
- Outdated research, research-assistant, technical-documentation and vision pages are removed from the patient-facing navigation. Their legacy URLs redirect to the product information page.
- The original progress-history page and appointment-preparation route are retained behind authentication. Progress snapshots are temporarily browser-only and account-partitioned; they are not server-backed or suitable for shared/public devices.
- The existing assessment/result UI and model workflow are retained behind authentication. They are **not yet a database-backed patient assessment workflow**; that is the next implementation phase.
- Legacy generic test/medicine recommendation strings remain in the backend model metadata for compatibility, but the updated patient-facing API strips those fields and the frontend uses appointment-preparation prompts instead. No tests or medicines are prescribed.

## Database tables

The ORM schema is in `backend/app/db/models.py`. Initial schema migration is in `backend/migrations/versions/`. See `backend/DB_SCHEMA.md` for the table purposes, relationships and seeding policy.

| Domain | Tables |
|---|---|
| Accounts and access | `users`, `roles`, `user_roles`, `user_profiles`, `user_settings`, `auth_sessions`, `email_verification_tokens`, `password_reset_tokens` |
| Organisations and care team | `organizations`, `organization_memberships`, `patient_profiles`, `patient_care_team` |
| Consent and audit | `consent_records`, `audit_logs` |
| Assessment and model outputs | `assessments`, `assessment_answers`, `patient_measurements`, `predictions`, `disease_definitions`, `measurement_definitions`, `symptom_definitions` |
| Patient record | `patient_diagnoses`, `patient_medications`, `patient_allergies`, `patient_documents`, `document_extraction_fields` |
| Clinician and follow-up | `clinician_reviews`, `care_encounters`, `referrals`, `follow_ups` |
| Clinical knowledge and recommendations | `guideline_sources`, `guideline_excerpts`, `recommendation_definitions`, `recommendation_sets`, `recommendation_items` |
| Notifications | `notifications` |

The disease catalogue is seeded from the existing seven disease labels. Measurement definitions, symptom catalogues and recommendation content intentionally remain unseeded until their Bangladesh-specific units, thresholds, wording, clinical source and approval are reviewed. The schema is not a populated clinical dataset and does not contain fake patients or invented clinical observations.

## Local setup (Windows PowerShell)

Use Python 3.11 or newer and Node.js compatible with the existing Vite project.

### 1. Backend environment

From the `OneHealthNet System` directory:

```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

The `.env.example` uses a local SQLite database for development and sets `FRONTEND_BASE_URL=http://127.0.0.1:5173`, matching the supplied frontend launcher. If a `.env` already exists, do not overwrite it; update that `FRONTEND_BASE_URL` value manually if needed. Keep `.env` private and never commit it.

### 2. Create the database schema

Still inside `backend`:

```powershell
alembic upgrade head
```

The API startup checks database connectivity and seeds the application roles and the seven-disease reference catalogue. It does not verify the Alembic revision itself and does not call `create_all()` automatically; run `alembic upgrade head` before starting the API.

For local development only, `python -m app.init_database` is available as a one-time bootstrap. Do not use `create_all()` as a production migration strategy.

### 3. Create the first platform administrator

Still inside `backend`:

```powershell
python -m app.bootstrap_admin
```

This command prompts for an administrator name, email and password. It creates a `platform_admin` account from the local console. Do not create administrator accounts through public registration.

### 4. Configure email

For local development, `DEV_SHOW_AUTH_LINKS=true` allows the API to return email verification and password-reset links in the response when SMTP is not configured. Use these links only on your local machine.

For staging/production, configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD` and `SMTP_FROM_EMAIL`; set `APP_ENV=production`, use a strong random `JWT_SECRET_KEY`, set `COOKIE_SECURE=true`, set `DEV_SHOW_AUTH_LINKS=false`, and use exact `CORS_ORIGINS` values. Configure the same-site frontend/API domain arrangement before launch. `COOKIE_SAMESITE=none` requires secure cookies.

### 5. Start the backend

From `OneHealthNet System` in a new PowerShell terminal:

```powershell
.\start-backend.ps1
```

Backend health: `http://127.0.0.1:8000/api/health`

### 6. Start the frontend

From `OneHealthNet System` in another terminal:

```powershell
.\start-frontend.ps1
```

Frontend: `http://127.0.0.1:5173`

The Vite development proxy forwards `/api` requests to the local backend. Keep the frontend API base as `/api` for this setup.

## Authentication API

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/auth/register` | Create a patient account and send verification |
| POST | `/api/auth/verify-email` | Verify an email token |
| POST | `/api/auth/resend-verification` | Resend verification instructions |
| POST | `/api/auth/login` | Sign in and issue an access token + refresh cookie |
| POST | `/api/auth/refresh` | Rotate the refresh token and renew the session |
| POST | `/api/auth/logout` | Revoke the refresh session and clear cookies |
| POST | `/api/auth/forgot-password` | Request a password-reset email |
| POST | `/api/auth/reset-password` | Set a new password using a reset token |
| GET | `/api/auth/me` | Current account |
| GET / PUT | `/api/account/profile` | View/update profile |
| GET / PUT | `/api/account/settings` | View/update preferences |
| POST | `/api/account/change-password` | Change password and revoke active sessions |

## Verification status of this package

- Backend Python modules passed compilation checks.
- The initial Alembic migration was applied successfully to a fresh local SQLite test database; PostgreSQL deployment still needs a separate staging migration test.
- Authentication workflows were exercised through local FastAPI integration tests using a test database.
- The Vue single-file components have not yet been built in this environment; run `npm ci` and `npm run build` locally before merging.

## Important limitations before any external pilot

This is the first implementation batch, not a declaration that the entire platform is production-ready.

1. The legacy assessment form still sends predictions to the existing model endpoint. The next phase must persist assessments, structured answers, measurements, predictions and model-version metadata against the logged-in patient.
2. Document extraction is still a temporary in-memory compatibility endpoint. It is authenticated and size-limited, but private object storage, malware scanning, ownership checks, extraction review and retention workflows must be completed before real patient documents are accepted.
3. Progress history is currently stored in browser `localStorage`, partitioned by account ID. It is not encrypted, synced, or server-backed. Avoid shared/public devices. A user may explicitly import older global assessment snapshots only after confirming they belong to that account; old autogenerated medical tasks are not imported.
4. The clinical knowledge, symptom, measurement and recommendation catalogues are deliberately not filled with unreviewed rules. A clinician-approved Bangladesh-specific source set and deterministic decision rules are required before patient-specific test suggestions are exposed.
5. A production deployment still needs a managed PostgreSQL service, HTTPS, secure secrets, rate limiting/WAF, backups and restore tests, monitoring, structured logs, vulnerability review, access-control tests and incident-response processes.
6. Publish and review Terms of Service, Privacy Notice, data-retention and consent wording before real users create accounts. Clinical screening consent is separate from account registration.
7. Your previously obtained DHS/NHANES permissions should be retained with their exact scope and conditions. Keep raw survey microdata and any restricted derivatives out of public repositories.

Do not place real patient data into this development build. Do not expose the local Vite development server or temporary tunnel publicly. Use synthetic test records until the security, privacy, clinical and operational controls have been reviewed.


## Patient-facing routes retained in the account foundation

The update keeps the original assessment, results, disease overview, progress history (`/progress`), and appointment-preparation (`/recommendations`) routes behind login. Research/technical routes (`/research`, `/assistant`, `/docs`, and `/vision`) are redirected out of the patient-facing navigation.

The progress history is still a temporary browser-only feature, not a server-backed patient record. In this update it is partitioned by authenticated account in local browser storage, reset from memory on logout/account switch, and clearly labelled as not encrypted or synced. Older global browser history is never assigned to an account automatically: the user may explicitly import its assessment snapshots only. Older autogenerated test/medication tasks are not imported.

Disease-specific content in the results experience is now limited to appointment-preparation prompts and questions. It does not prescribe tests, medicines, doses, or treatment. The previous generic disease metadata remains in the backend for compatibility with the existing model API, but the patient-facing detail and preparation pages no longer render those old static recommendation strings.

## Local URLs

The supplied PowerShell launcher starts Vite at `http://127.0.0.1:5173`. The backend `FRONTEND_BASE_URL` default and `.env.example` use that exact origin so development verification and password-reset links return to the running frontend. If you use a different host or port, update `backend/.env` accordingly and ensure it appears in `CORS_ORIGINS`.

## Current limitations

Assessment predictions and progress snapshots are not yet persisted to the application database. The uploaded document extraction endpoint is still in-memory and has no private file storage, malware scanning, or clinician verification workflow. Do not use real patient records, real patient uploads, or the public tunnel script for a pilot. A production deployment still requires database-backed assessment endpoints, secure document handling, rate limiting, PostgreSQL staging tests, SMTP verification, clinical governance, and independent security review.
