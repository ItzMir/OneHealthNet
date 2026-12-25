# OneHealthNet database design

This document describes the initial persistent product schema. The schema is relational (SQLAlchemy 2.x) and designed for PostgreSQL in staging/production. SQLite is supported for local development only.

## Important distinction

A database schema describes how data is stored; it is not itself a populated clinical dataset. This migration creates 36 application tables, but it deliberately does not create fake patients, fake assessments, unreviewed clinical thresholds, or invented guideline recommendations. Reference catalogues that require clinical judgement remain empty until a qualified reviewer has approved their content.

## Account and access domain

| Table | Purpose |
|---|---|
| `users` | Login identity, email verification, password hash, status and account timestamps |
| `roles` | System role catalogue: patient, CHW, clinician, organisation administrator, platform administrator |
| `user_roles` | User-to-role assignments; public registration only assigns `patient` |
| `user_profiles` | Personal profile, language and Bangladesh location fields |
| `user_settings` | Language, timezone and notification preferences |
| `auth_sessions` | Refresh-session hashes, expiry and revocation |
| `email_verification_tokens` | Hashed one-time email-verification tokens |
| `password_reset_tokens` | Hashed one-time password-reset tokens |

## Patient, organisation and care-team domain

| Table | Purpose |
|---|---|
| `patient_profiles` | Patient-specific identifier and contact preferences linked to an account |
| `organizations` | Clinics, NGO programmes, health projects or other participating organisations |
| `organization_memberships` | User membership and organisation-level role |
| `patient_care_team` | Explicit patient-to-CHW/clinician/coordinator assignment and access period |
| `consent_records` | Versioned purpose-specific consent grants, declines and withdrawals |

## Assessment and patient-record domain

| Table | Purpose |
|---|---|
| `assessments` | Assessment lifecycle, patient, creator, consent reference, chief concern, history snapshots, completeness and model version |
| `assessment_answers` | Structured symptom/questionnaire responses |
| `patient_measurements` | Time-stamped values with units, source and verification status |
| `predictions` | Per-target probability, risk band, model version and limitations for an assessment |
| `patient_diagnoses` | Clinician-recorded or patient-reported diagnosis history with provenance/status |
| `patient_medications` | Medication history; not an instruction to start, stop or change medication |
| `patient_allergies` | Patient allergy and reaction history |
| `patient_documents` | Private document metadata, storage key, checksum, scan/extraction status and retention dates |
| `document_extraction_fields` | Candidate values extracted from a document with review status and reviewer |

## Clinical review and follow-up domain

| Table | Purpose |
|---|---|
| `clinician_reviews` | Clinician review state, clinical summary, notes and follow-up date |
| `care_encounters` | Patient encounters and clinician/organisation association |
| `referrals` | Referral reason, receiving organisation, urgency and status |
| `follow_ups` | Planned/completed follow-up tasks and assignment |

## Clinical knowledge and recommendation domain

| Table | Purpose |
|---|---|
| `disease_definitions` | Seven current model target descriptions and target type |
| `measurement_definitions` | Canonical measurement codes, units, accepted units, value bounds and review flags |
| `symptom_definitions` | Reviewed symptom catalogue and patient-facing English/Bangla questions |
| `guideline_sources` | Source identity, issuer, version, jurisdiction, licensing note and review status |
| `guideline_excerpts` | Curated excerpt, source link, section/page, review status and retrieval metadata |
| `recommendation_definitions` | Versioned recommendation content, evidence references, safety conditions and approval state |
| `recommendation_sets` | Recommendation-generation record, ruleset version, retrieval trace and clinician approval state |
| `recommendation_items` | Individual discussion/test/lifestyle/consultation items, evidence and user/clinician decisions |

## Audit and notification domain

| Table | Purpose |
|---|---|
| `audit_logs` | Actor, patient, action, resource, timestamp and limited request metadata |
| `notifications` | In-app notification records and read state |

## Core relationships

- A `User` may have one `UserProfile`, one `UserSetting` and (for patient accounts) one `PatientProfile`.
- A `PatientProfile` belongs to a `User` and may have many care-team links, consent records, assessments, measurements, documents, diagnoses, medications, allergies, encounters, referrals and follow-ups.
- Each `Assessment` belongs to a patient and creator and may have one consent reference, many answers, predictions, linked documents, clinician reviews and recommendation sets.
- Each `Prediction` belongs to an assessment and records the model name/version used for that result.
- A `RecommendationSet` belongs to an assessment, contains `RecommendationItem` rows and records the exact ruleset and retrieval metadata used.
- `GuidelineExcerpt` rows refer to `GuidelineSource` records. Recommendation definitions/items retain evidence identifiers so that outputs can be traced to approved sources.
- Every account can have multiple `AuthSession` rows; refresh credentials are stored only as hashes.

## Seeding policy

The application startup seeds only the five system roles and the seven disease catalogue entries sourced from the existing application's disease metadata. It does not seed clinical action rules.

Before patient-specific assessment or recommendation workflows are enabled, the product team must approve and seed:

1. Bangladesh-specific measurement definitions, canonical units, accepted units and value-range validation.
2. Symptom definitions and their Bangla/English patient wording.
3. Guideline source records and licensed/approved excerpts, with current version and review status.
4. Deterministic recommendation definitions, eligibility criteria, exclusions, safety notes and clinician-review rules.
5. Model release metadata, input eligibility and limitations for each supported country/population.

## Security and implementation notes

- Public account registration creates only the `patient` role. Staff roles must be assigned by an authorised administrative workflow.
- The schema supports care-team assignment, but this first batch does not yet expose patient-record CRUD endpoints or enforce per-patient access to records. Do not enter real patient data until those endpoints and ownership/role checks are implemented and tested.
- Document metadata fields exist, but private object storage, malware scanning, access-controlled file retrieval and retention jobs are not implemented in this batch. The temporary extraction endpoint must only be tested with synthetic documents.
- Consent records are separate from account registration. The registration acknowledgement is not clinical consent, research consent or permission to share records with a partner.
- JSON columns store versioned snapshots or flexible questionnaire structures; core identity, ownership, timestamps and major workflow links remain relational.
- Use Alembic migrations for schema changes. Do not use `Base.metadata.create_all()` against production.

## Inspect the live local database

From `OneHealthNet System\backend` with the backend virtual environment active:

```powershell
python -m app.inspect_database
```

This read-only command prints the resolved database file, Alembic revision, every table, column names/types, foreign keys and row counts. It never prints row contents or personal information. The platform-admin-only API equivalent is `GET /api/admin/database/overview`.

For this local configuration (`sqlite:///./onehealthnet_dev.db`), the database file is resolved relative to the backend working directory. If `.env` uses a different `DATABASE_URL`, inspect that configured database instead.

## Current persistence boundary

Registration, roles, profiles, settings, verification/reset tokens, sessions and audit events are persisted. The current `/api/predict` endpoint still does not create `assessments`, `patient_measurements` or `predictions` rows. Progress snapshots remain account-partitioned in browser storage. The schema contains those tables, but their existence does not mean the workflow writes to them. Server-side assessment persistence must be added together with explicit patient consent and record ownership checks.

## Clinical knowledge ingestion and approval

A manifest template is provided at `clinical_knowledge/manifest.example.json`. Only import short excerpts from material the organisation is legally permitted to store and use, including commercial use where applicable. Each excerpt must retain exact section/page references and source version.

Import a completed manifest from `backend`:

```powershell
python -m app.ingest_guidelines .\clinical_knowledge\your_manifest.json
```

Import always creates pending-review source/excerpt records and draft recommendation rules. It never auto-approves anything. A platform administrator may approve source provenance/licensing after checking permission. A user with the `clinician` role must approve excerpts and recommendation rules after clinical review:

```powershell
python -m app.review_clinical_content --reviewer-email clinician@example.com --source-code YOUR-SOURCE-CODE --approve-source
python -m app.review_clinical_content --reviewer-email clinician@example.com --source-code YOUR-SOURCE-CODE --approve-excerpts
python -m app.review_clinical_content --reviewer-email clinician@example.com --source-code YOUR-SOURCE-CODE --approve-recommendations
```

Recommendation rule conditions must include `disease_keys` and at least one of `attribution_features_any` or `attribution_features_all`. Optional supported conditions are `risk_levels_any`, `attribution_direction` (`positive`, `negative`, or `any`) and `minimum_abs_attribution`. Unknown rule keys fail closed. A rule is not eligible unless every referenced excerpt and its source are approved and the source is currently effective.

Retrieval currently uses transparent TF-IDF ranking over the exact approved excerpts linked to each rule. The model attribution can select matching feature context, but it cannot create a test/referral rule. If no approved rule and evidence match exists, the endpoint returns no patient suggestion. This is an initial lexical RAG baseline, not yet a multilingual dense-vector retrieval system. Do not load copyrighted medical books without verifying the precise storage, derivative-work and commercial-use permissions.

## Local staff-role assignment

Public registration remains patient-only. To give a verified account a clinician role for content review, an existing platform administrator can run this from the backend directory:

```powershell
python -m app.grant_staff_role --admin-email YOUR-ADMIN-EMAIL --target-email CLINICIAN-ACCOUNT-EMAIL --role clinician
```

The command prompts for the administrator password and requires explicit confirmation. It writes an audit event. Do not grant a clinical role to an unqualified person. This local CLI is not a substitute for a full staff identity/credential verification workflow.
