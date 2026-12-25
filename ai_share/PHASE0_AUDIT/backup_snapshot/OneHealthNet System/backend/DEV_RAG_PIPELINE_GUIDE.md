# OneHealthNet — Local development RAG corpus and evaluation

## Purpose

This addition gives OneHealthNet a separate, local-only development corpus. It can read:

1. Existing `guideline_sources`, `guideline_excerpts`, `guideline_excerpt_references`, `recommendation_definitions` and `guideline_source_rights` from the configured development database.
2. Local JSON staging manifests.
3. Every extractable-text PDF under a local resource folder.

The utility can index excerpts that are still `pending_review` and simulate rules that are still `draft`. It deliberately does **not** update source, rights, excerpt or rule approval states. It does not write to the OneHealthNet database, read patient tables, add an API route, or show results in the frontend.

This is a development experiment, not a patient-care feature. Use synthetic scenarios only. Do not use real patient records. Development previews are not clinical recommendations, prescriptions or laboratory orders.

## Why this is separate from the patient pathway

The normal `generate_evidence_guidance()` function remains rights- and approval-gated for the patient-facing application. Do not weaken that function or change its approved-content filters.

The new CLI is isolated and runs only when `APP_ENV` is not `production`. It indexes local evidence for development testing. During rule simulation it:

- evaluates the same bounded, allow-listed patient-condition rule grammar as the application;
- applies the existing optional attribution filter (a scenario without synthetic attribution data fails a rule that requires it);
- applies the existing duplicate-measurement guard;
- retrieves only the exact excerpt IDs linked to the matched rule;
- excludes excerpts or sources explicitly marked `rejected`;
- returns exact source/page provenance and marks every result `development_only=true`, `patient_visible=false`, and `not_a_test_order=true`.

A draft rule is included for simulation, but it is never promoted to approved.

## 1. Apply the files

Copy the files from this patch into the matching locations in your existing project:

- `backend/app/dev_rag_pipeline.py`
- `backend/tests/test_dev_rag_pipeline.py`
- `backend/tests/fixtures/dev_rag_scenarios.example.json`
- `backend/requirements-dev-rag.txt`

Do not replace existing application files, model artifacts, `.env`, local databases, or clinical resource folders.

Use the assessment/RAG branch as the working branch:

```powershell
cd "C:\Mir\OneHealthNet"
git status --short
git switch codex/priority-1-assessment-context
git pull
```

If Git reports local changes, do not discard them. Preserve or commit/stash them before switching branches.

## 2. Install the optional local dependencies

```powershell
cd "C:\Mir\OneHealthNet\OneHealthNet System\backend"
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev-rag.txt
```

The requirements file installs `pdfplumber` and `sentence-transformers`; the main backend environment already supplies the application's SQLAlchemy and scikit-learn dependencies.

The first E5 model load may download `intfloat/multilingual-e5-small` if it is not already cached. Ensure the machine can reach the model repository for the first download. The utility explicitly reports whether E5 is active or whether it fell back to TF-IDF.

## 3. Confirm the configured development database

Run these from the `backend` directory:

```powershell
alembic current
python -m app.inspect_database
```

The source database is read-only for this utility. It reads only the clinical knowledge catalogue and rule tables, not patient/account tables. The utility does not perform migrations. The code also refuses non-SQLite/remote database URLs and refuses `APP_ENV=production`. On the current branch, `alembic current` should show `c8a1f4e72d90` before building from the database.

If the local database is not at the current migration head or is missing the source/excerpt/rule tables, stop and reconcile the database first. Do not point this utility at a production database.

## 4. Build the development corpus

Set the exact folder containing your downloaded source PDFs. The example below uses the resource-folder name from the earlier local guide; change it if your folder is elsewhere.

```powershell
$PdfFolder = "$env:USERPROFILE\Downloads\OneHealth Resources"
$ManifestFolder = ".\clinical_knowledge\stage3\manifests"

python -m app.dev_rag_pipeline build `
  --pdf-folder $PdfFolder `
  --manifest-dir $ManifestFolder `
  --output-dir ".\clinical_knowledge\dev_rag" `
  --require-e5
```

The optional `--registry` argument accepts a JSON file with this shape:

```json
{
  "documents": [
    {
      "file_name": "EXACT_LOCAL_FILENAME.pdf",
      "source_code": "STABLE_SOURCE_CODE",
      "title": "Exact publication title",
      "issuing_organization": "Publisher or issuing organization",
      "version": "Exact edition/date",
      "jurisdiction": "BD",
      "source_url": "https://publisher.example/exact-document.pdf",
      "language": "en"
    }
  ]
}
```

Use the exact local filename and publication details from the PDF itself or publisher record. Do not invent a publisher, edition, URL, or jurisdiction. If no registry is supplied, the utility uses the filename/PDF title as provisional metadata and clearly marks it unverified.

The build process:

- includes pending database excerpts and snapshots all existing recommendation rules, including drafts;
- parses manifests that have a `source` object and non-empty `excerpts` array;
- extracts text from local PDF pages using `pdfplumber`;
- records page references and SHA-256 hashes;
- merges identical source passages while retaining linked excerpt IDs and page references;
- embeds passages using the E5 `passage: ` prefix;
- creates an isolated JSONL + NumPy vector index.

Scanned/image-only PDF pages without extractable text are counted but not OCR'd by this utility. Use your previously prepared OCR/staging manifests for those pages. The utility never fabricates text from an image.

The default index is inside `backend\clinical_knowledge\dev_rag\`, which the repository `.gitignore` already excludes. Do not commit the index, downloaded PDFs, manifests, or embeddings.

For a quick code/path test without downloading/building E5, run `build` with `--no-e5`. That produces a TF-IDF-only index. It is not the full E5 acceptance test.

## 5. Search the entire local corpus

Example:

```powershell
python -m app.dev_rag_pipeline search `
  --index-dir ".\clinical_knowledge\dev_rag" `
  --query "HbA1c testing and assessment of glycaemic status" `
  --top-k 8
```

Results show the retrieval method, source title, issuing organization, edition, language, excerpt, source code, and page reference. Scores are reciprocal-rank-fusion scores, not clinical confidence or probability.

A TF-IDF result is explicitly labelled `tfidf_fallback`. For the full dense/hybrid run, the output should report `multilingual_e5_plus_tfidf_rrf`.

## 6. Simulate draft rules with synthetic profiles

Copy the example scenario file or edit it in place:

```powershell
Copy-Item ".\tests\fixtures\dev_rag_scenarios.example.json" `
  ".\clinical_knowledge\dev_rag\scenarios.json" -Force
```

Open `scenarios.json` and adapt each `patient_context` to the exact fields/conditions used by the current rules. `expected_rule_codes` is optional; add it only after inspecting the actual rules and deciding the correct expected output for that synthetic case.

The scenario file must contain `"synthetic_only": true`. Each case can contain only a case ID, a disease key, a risk band, an allow-listed scalar `patient_context`, and optional expected rule codes. Identifying fields such as patient name, phone, address, email, or patient ID are rejected.

Run:

```powershell
python -m app.dev_rag_pipeline evaluate `
  --index-dir ".\clinical_knowledge\dev_rag" `
  --scenarios ".\clinical_knowledge\dev_rag\scenarios.json" `
  --report ".\clinical_knowledge\dev_rag\evaluation_report.json" `
  --top-k 3
```

The report separates:
- matched rule codes;
- returned evidence-backed development previews;
- rules suppressed by duplicate-measurement guards;
- rules blocked by missing exact linked evidence;
- expected-output checks, where `expected_rule_codes` were supplied.

The engine will not search unrelated evidence to rescue a rule with missing linked excerpts. A match without exact linked evidence produces no preview.

## 7. Run tests

```powershell
python -m compileall -q app tests
python -m unittest tests.test_dev_rag_pipeline -v
python -m unittest tests.test_rag_rules tests.test_rag_synthetic_pipeline tests.test_patient_context tests.test_assessment_persistence -v
```

The first test command covers chunking, manifest provenance, rank fusion, retrieval abstention, synthetic-only scenario validation and rejection of identifying fields. The second command covers the existing application rule engine, synthetic RAG behaviour, patient context and assessment persistence.

## 8. What success looks like

For a successful full E5 index build:

- the build report says `E5 embeddings: ENABLED`;
- `index_metadata.json` has `embedding_enabled: true`;
- `embedding_model` matches the application's configured `RAG_EMBEDDING_MODEL`;
- `embeddings.npy` row count equals `document_count`;
- source, excerpt and rule statuses in the original database remain unchanged.

For search:
- `retrieval_method` is `multilingual_e5_plus_tfidf_rrf`;
- returned documents have exact source/page references;
- obviously unrelated queries can return no result rather than arbitrary passages.

For rule simulation:
- a matched rule retrieves only its exact linked excerpt IDs;
- pending source/excerpt/rule material is clearly marked as a development preview;
- missing context, failed conditions, rejected content and duplicate guards suppress a suggestion;
- every preview is `patient_visible: false` and `not_a_test_order: true`.

## 9. Boundaries and next milestone

This patch validates the corpus and the evidence-selection path using real downloaded documents and synthetic profiles. It does not automatically invent new recommendation rules from the PDFs, because a document mentioning a laboratory test is not sufficient evidence that every patient should receive it.

The next work after the first successful build is:

1. Inspect the actual five draft rules and their linked excerpts in `clinical_knowledge\dev_rag\rules.json`.
2. Create synthetic cases for each rule, including positive, negative, missing-data and duplicate-measurement cases.
3. Expand the draft rule catalogue across the intended disease areas, using exact evidence from the indexed sources.
4. Measure retrieval relevance and citation correctness.
5. Only after those results are reviewed, connect a validated development ruleset to a separate controlled patient-facing workflow.

Passing these tests is evidence of software integration, not clinical validation. A qualified clinician must review the test-topic rules and their use in the intended population before any real patient release.
