# OneHealthNet v5 — Clinical RAG + SHAP/IG

## Scope and guardrails

This update adds a clinician-governed rule + retrieval pipeline and optional SHAP expected-gradient explanations. It does not auto-create clinical content, make diagnoses, order tests or refer patients. A discussion topic appears only when a clinician-approved recommendation rule passes BOTH (a) patient eligibility conditions and (b) observed model-attribution conditions, and it retrieves linked excerpts from a current, approved, rights-authorized source. No approved rule/source means no suggestion.

No medical guideline content or recommendation rules are preloaded. This is deliberate: the source rights and local clinical applicability must be confirmed before content can enter the patient-facing knowledge base.

## 1. Install v5

Stop both backend and frontend servers (`Ctrl+C`) and create a full project backup. Extract the ZIP and run the included installer from PowerShell:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
$extract = "$env:USERPROFILE\Downloads\OneHealthNet_v5"
Expand-Archive -LiteralPath "$env:USERPROFILE\Downloads\OneHealthNet_RAG_SHAP_Update_v5.zip" -DestinationPath $extract -Force
& "$extract\onehealthnet_upgrade\Apply-Update-v5.ps1" -ProjectRoot "C:\Mir\OneHealthNet"
```

The installer overlays only included files, backs up each replaced file outside the project folder, and never overwrites `.env`, SQLite databases or model artifacts.

## 2. Apply the small database migration

Open PowerShell in the backend directory:

```powershell
cd "C:\Mir\OneHealthNet\OneHealthNet System\backend"
.\.venv\Scripts\Activate.ps1
python -m compileall -q app migrations tests
python -m unittest tests.test_rag_rules tests.test_assessment_persistence tests.test_explainability_fallback -v
alembic current
alembic upgrade head
```

This migration adds:
- `guideline_sources.reuse_permission_status` and `permission_reference`;
- `guideline_excerpts.embedding_json` and `embedding_model`.

Existing source rows default to `pending_verification`, so older imported content is NOT automatically retrievable after migration. This is intentional. Existing patient tables and the 4 model checkpoint/scaler files are not changed.

Start backend in PowerShell 1:

```powershell
cd "C:\Mir\OneHealthNet\OneHealthNet System"
.\start-backend.ps1
```

Start frontend in PowerShell 2:

```powershell
cd "C:\Mir\OneHealthNet\OneHealthNet System\frontend"
npm run build
npm run dev
```

## 3. Check clinical knowledge status

Sign in to OneHealthNet, then open PowerShell 3. (The endpoint needs a valid Authorization bearer token; easiest is to use the authenticated browser session's DevTools or Swagger.) Open Swagger at `http://127.0.0.1:8000/docs` and call `GET /api/clinical-knowledge/status`.

It reports source/excerpt/rule review states, rights-authorized source count, embedded excerpt count, retrieval method and explainability setting. An empty knowledge base is expected at this stage.

## 4. Find and clear rights for a guideline

Review `SOURCES_TO_REVIEW_v5.md` before ingestion.

Known candidates and cautions:
- DGHS *National Guideline on Diabetes Mellitus*, First Edition July 2023: locally relevant; this review did not find a clear commercial/electronic text-reuse license. Obtain written permission or document another legal basis before ingesting excerpts.
- DGHS *National Guideline on Hypertension*, 2nd Edition November 2023: the PDF's copyright page expressly prohibits commercial use/electronic distribution without publisher permission. Do NOT ingest it into a commercial RAG corpus without written permission.
- WHO HEARTS 2020, KDIGO 2024 CKD, ADA 2026, current liver/MASLD guidance and updated lipid guidance are candidate references only. Verify license/reuse terms, exact editions and Bangladesh applicability for each source.

A source's public availability does not itself prove that storing and redistributing excerpts in a commercial product is allowed. Record the actual license or written-permission reference. The `--commercial-use-confirmed` argument is an explicit operator attestation, not an automated legal check.

## 5. Import a rights-cleared PDF (text-layer PDFs only)

The importer never OCRs a scanned PDF. It extracts chunks with page numbers and stores them as `pending_review`; it creates no recommendation rules and approves nothing automatically.

Example command (replace every placeholder only after rights review):

```powershell
python -m app.ingest_guideline_pdf "C:\Guidelines\rights-cleared-guideline.pdf" `
  --source-code "BD-DGHS-DM-2023-RIGHTS-CLEARED" `
  --title "Exact guideline title" `
  --organization "Issuing organization" `
  --version "Edition and date" `
  --jurisdiction BD `
  --source-url "https://official-source-url" `
  --language en `
  --license-note "Exact license or written-permission scope, including electronic storage/display/commercial use" `
  --permission-reference "Permission letter reference or exact open-license identifier" `
  --commercial-use-confirmed
```

Review the extracted chunks manually for paragraph integrity, headings, tables, page numbers, context and transcription errors before approval. Do not ingest a prohibited DGHS hypertension PDF unless written permission is obtained.

Alternatively, use `clinical_knowledge/manifest.example.json` with manually transcribed short excerpts that are permitted for reuse, then:

```powershell
Copy-Item .\clinical_knowledge\manifest.example.json .\clinical_knowledge\manifest.json
# Edit manifest.json: set reuse_permission_status to authorized ONLY after permission is verified,
# replace permission_reference with real evidence, paste permitted excerpts and add draft rules.
python -m app.ingest_guidelines .\clinical_knowledge\manifest.json
```

The importer rejects `pending_verification` and placeholder permission references.

## 6. Approve source, excerpts, and rules separately

A separate existing active platform administrator or clinician must approve source metadata and rights. A qualified clinician account must approve medical excerpts and recommendation rules. Do not give yourself clinician status unless you are qualified and formally authorized.

If a qualified clinician account has been registered and email-verified, a platform administrator can grant that role from a local console:

```powershell
python -m app.grant_staff_role --admin-email "ADMIN_EMAIL" --target-email "CLINICIAN_EMAIL" --role clinician
```

The command asks for the platform administrator password and explicit confirmation. Verify the clinician's professional credentials out-of-band first.

Review/approve source metadata (platform admin or clinician):

```powershell
python -m app.review_clinical_content --reviewer-email "REVIEWER_EMAIL" --source-code "YOUR_SOURCE_CODE" --approve-source
```

Review excerpts (clinician only):

```powershell
python -m app.review_clinical_content --reviewer-email "CLINICIAN_EMAIL" --source-code "YOUR_SOURCE_CODE" --approve-excerpts
```

Author recommendation definitions in the manifest. Every rule MUST include both:
- `patient_conditions`: an allow-listed `all`/`any` expression over fields from `HealthInput` (for example age threshold and test missingness);
- `attribution_features_any` or `attribution_features_all`, plus direction and attribution threshold.

Rule operators: `eq`, `ne`, `in`, `gte`, `gt`, `lte`, `lt`, `present`, `missing`. Fields outside the declared health-input schema fail closed. `patient_conditions` cannot be empty. A rule also needs linked `evidence_excerpt_indexes` and a clinician-authored title/explanation/safety notes.

Review rules (clinician only):

```powershell
python -m app.review_clinical_content --reviewer-email "CLINICIAN_EMAIL" --source-code "YOUR_SOURCE_CODE" --approve-recommendations
```

Do not approve example/demo rules as clinical recommendations. Have a local clinician review the target population, triggers, exclusions, existing measurements, what test is being discussed, and when primary care vs specialist discussion is appropriate.

### Current patient-context limitation

The first rule matcher evaluates the fields submitted in the current assessment (`HealthInput`). It does not yet reconcile all older patient measurements, uploaded reports, or measurement dates across the full patient timeline. Therefore, do not author rules that assume a test has never been done unless the rule checks a field actually present in the current assessment. Before any live clinical use, add and validate longitudinal measurement freshness/deduplication and clinician verification. In this version every suggestion remains a discussion topic awaiting clinician review, not an instruction to repeat a test.

## 7. Generate multilingual embeddings

Install the optional RAG package in the backend virtual environment:

```powershell
pip install -r requirements-rag-shap.txt
```

Then build embeddings only for approved excerpts:

```powershell
python -m app.embed_guideline_excerpts
```

The configured default model is `intfloat/multilingual-e5-small`. It expects `query:` and `passage:` prefixes; the code applies these. Its model card reports 94 languages and a Mr. TyDi Bengali retrieval benchmark, but that does not establish clinical retrieval accuracy for Bangladeshi medical queries. The first run downloads model weights, so it needs internet access. Benchmark retrieval against clinician-written Bangla and English queries before enabling it for patients.

The current hybrid retriever stores 384-dimensional vectors as JSON on approved excerpt rows and combines dense rank with TF-IDF using reciprocal-rank fusion. This is appropriate for an initial small curated corpus. For a larger deployment, migrate embeddings to PostgreSQL + pgvector or another managed vector store and evaluate latency/relevance.

If sentence-transformers is not installed, or relevant excerpts do not have matching embeddings, the engine reports and uses TF-IDF fallback. It never uses unapproved excerpts.

## 8. Enable SHAP only with the correct background population

Integrated Gradients remains the default and continues to work without extra packages. SHAP GradientExplainer is optional. It requires the *actual de-identified model training split* in the canonical 104-feature order. Do not use Bangladesh survey records, validation/test rows, a random external population, or invented data as SHAP backgrounds for an NHANES-trained model. If the original training split cannot be lawfully accessed, keep Integrated Gradients.

Prepare a CSV with exactly these column names and no ID/name/date columns:
`backend\artifacts\onehealthnet\models\kg_feature_order.json`

Then run:

```powershell
python -m app.prepare_shap_background "C:\AuthorizedData\onehealthnet_nhanes_training_104.csv" `
  --split-name training `
  --source-dataset "NHANES training split used for OneHealth-Net v3" `
  --permission-reference "YOUR VERIFIED DATA PERMISSION REFERENCE" `
  --confirm-authorized-training-data `
  --max-rows 100
```

The tool requires at least 32 rows, accepts 32–500, removes all-empty rows, samples deterministically, applies the saved seed-specific median imputers and scalers, and saves one standardized background file for each seed. It records file SHA-256 and feature order in `artifacts/onehealthnet/explainability/manifest.json`.

Install SHAP (included in `requirements-rag-shap.txt`) and only then set the following in backend `.env`:

```env
EXPLAINABILITY_METHOD=shap
SHAP_NSAMPLES=64
SHAP_BACKGROUND_DIR=./artifacts/onehealthnet/explainability
```

Restart FastAPI. If SHAP is not installed, its background is missing, or the calculation fails, the API falls back to Integrated Gradients and includes an `explainability_warning`. Inspect the recorded SHAP additivity residuals and test repeatability before enabling it for users. SHAP values are not causal effects and do not decide whether a test/referral is medically indicated.

## 9. Inspect outputs

After a synthetic patient assessment:
- `GET /api/assessments` and `GET /api/assessments/{id}` return the user's own stored explanation and evidence guidance;
- `GET /api/clinical-knowledge/status` shows corpus approval and embedding status;
- DB Browser for SQLite can inspect `guideline_sources`, `guideline_excerpts`, `recommendation_definitions`, `predictions`, `recommendation_sets` and `recommendation_items`.

Use synthetic data only. No local public tunnel. A recommendation remains a discussion topic, never a lab order, referral, diagnosis or medication instruction. The current patient workflow does not grant clinician/CHW access to patient records; that is a separate access-control implementation.

## 10. Evaluation gate before calling the RAG practical/accurate

Prepare a clinician-adjudicated gold set (English and Bangla, representative patient contexts and negative controls). Measure Recall@5, Precision@5, nDCG@5, citation correctness/currentness, no-evidence abstention correctness, rule-trigger sensitivity/specificity, and unsupported suggestion rate (target 0). Record clinician overrides and adverse/unsafe suggestions. A high vector similarity score is not evidence that a test is clinically appropriate. Test that already-completed tests are not suggested again and that missing contextual data causes abstention when required.
