# OneHealthNet — Medical Knowledge Base and Local LLM (v6)

This is a v5 overlay. Back up the project first and apply it only to a system where the v5 RAG/SHAP migration and code have already been installed. This package does not add medical recommendations or approved clinical rules.

## Architecture decision

- Retrieval and embeddings remain in the existing v5 service: multilingual-E5-small + TF-IDF reciprocal-rank fusion.
- Clinician-authored, approved rules and current, rights-cleared excerpts remain the only way to create discussion topics.
- Qwen3.5 9B served locally through Ollama is an optional *language-drafting* layer only. It receives approved discussion text and approved source excerpts; it receives no patient name, ID, raw clinical input, model probability or SHAP attribution.
- The LLM cannot select or recommend a test, diagnosis, referral, medication, threshold or follow-up interval. Its output is tagged `draft_requires_clinician_review` and `patient_visible: false`.
- If Ollama is unavailable, assessment creation and the existing RAG output continue without generated summaries.

## A. Apply v6

1. Stop backend and frontend.
2. Back up `C:\Mir\OneHealthNet`.
3. Extract this archive. Run `Apply-Update-v6.ps1` as shown in the top-level README.
4. Activate the existing backend virtual environment.
5. Run:

```powershell
cd "C:\Mir\OneHealthNet\OneHealthNet System\backend"
.\.venv\Scripts\Activate.ps1
python -m compileall -q app tests
python -m unittest tests.test_llm_service tests.test_medlineplus_downloader tests.test_rag_rules tests.test_assessment_persistence tests.test_explainability_fallback -v
```

No database migration is required for v6.

### Configure the clinical RAG deployment context

Add this to the existing backend `.env` file (do not replace the file):

```dotenv
CLINICAL_RAG_DEPLOYMENT_CONTEXT=unknown
```

Before using clinical content, replace `unknown` only with the deployment context that actually applies: `noncommercial_public_benefit`, `commercial`, or `paid_b2g`. It must exactly match the context recorded in each source's verified rights record. An unknown or mismatched context allows metadata inventory but blocks clinical content processing, retrieval and display. Restart the backend after changing the setting.

## B. Install the local base LLM

Recommended initial model: `qwen3.5:9b` from the Qwen family, served by Ollama. The model card lists Apache-2.0 for the model weights. That licence does not license medical source content; each clinical source retains its own rights.

1. Install Ollama for Windows from https://ollama.com/download/windows.
2. Open PowerShell and pull the model:

```powershell
ollama pull qwen3.5:9b
ollama run qwen3.5:9b
```

Type a short test prompt, then exit the interactive session. Keep the Ollama service running while the backend is using it. Test its HTTP API:

```powershell
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:11434/api/chat" -ContentType "application/json" -Body (@{
  model = "qwen3.5:9b"
  stream = $false
  messages = @(@{ role = "user"; content = "Reply with the word READY only." })
} | ConvertTo-Json -Depth 6)
```

3. Add the following variables to the existing backend `.env` (do not overwrite `.env`):

```dotenv
LLM_ENABLED=true
LLM_PROVIDER=ollama
LLM_BASE_URL=http://127.0.0.1:11434
LLM_MODEL=qwen3.5:9b
LLM_TIMEOUT_SECONDS=45
LLM_NUM_PREDICT=320
```

4. Restart the backend. Check `GET /api/clinical-knowledge/status` as an authenticated user. The `llm` object should report `enabled: true`, `provider: ollama`, and `model: qwen3.5:9b`.

For a production deployment, host Ollama on a dedicated, access-controlled inference server inside the government/private network. Do not expose port 11434 to the public internet. Use TLS/reverse-proxy access controls between the API and inference service. Validate English and Bangla output with native-speaking clinicians before use. Do not assume language ability from a model's general multilingual claims.

## C. Populate the first medical test reference library

The downloader deliberately collects only MedlinePlus `/lab-tests/` pages. MedlinePlus explicitly identifies its medical test information in English and Spanish as public-domain material. It excludes the A.D.A.M. Medical Encyclopedia, drug monographs, general health pages, images and other third-party material. Attribution is required: `Source: MedlinePlus, National Library of Medicine.`

Install downloader dependencies:

```powershell
pip install -r requirements-knowledge-base.txt
```

Download the current test catalogue and produce a manifest:

```powershell
python -m app.download_medlineplus_tests --output clinical_knowledge/medlineplus_tests_manifest.json --max-pages 1000 --delay-seconds 0.5
```

The output is a JSON manifest with one excerpt per section, source URLs and page references. It is **not** an approved clinical pathway. Inspect the `download_report` at the bottom of the JSON. Review failures and open a sample of each type of test page. Do not ingest if the output contains navigation/footer noise or the extractor failed to capture the medical text.

Import the manifest:

```powershell
python -m app.ingest_guidelines .\clinical_knowledge\medlineplus_tests_manifest.json
```

This creates a source and excerpts in pending-review state. It creates no recommendation definitions and no tests become visible to patients. Keep this exact manifest as the versioned source snapshot.

Ask an authorized clinician reviewer to approve the MedlinePlus source and excerpts. First read `source.source_code` from the manifest, then run:

```powershell
python -m app.review_clinical_content --reviewer-email "CLINICIAN_EMAIL" --source-code "NLM-MEDLINEPLUS-MEDICAL-TESTS-YYYYMMDD" --approve-source
python -m app.review_clinical_content --reviewer-email "CLINICIAN_EMAIL" --source-code "NLM-MEDLINEPLUS-MEDICAL-TESTS-YYYYMMDD" --approve-excerpts
```

Replace the example date with the actual generated `source_code`. Only qualified staff with the required role should approve content.

After approval, generate embeddings:

```powershell
python -m app.embed_guideline_excerpts
```

Check `/api/clinical-knowledge/status`. Confirm that the source and excerpts are approved and the embedded excerpt count is increasing. The existing v5 retrieval engine uses `intfloat/multilingual-e5-small` with `query:` and `passage:` prefixes and a TF-IDF fallback.

To add rules later, edit the same saved manifest and add clinician-authored objects under `recommendations`. Use `evidence_excerpt_indexes` as **zero-based indexes** into its unchanged `excerpts` array. Re-run `python -m app.ingest_guidelines .\clinical_knowledge\medlineplus_tests_manifest.json`. The v6 importer allows new rules to be added to an already-approved source only if every excerpt in the manifest matches an existing approved excerpt by checksum; new/changed excerpt text is rejected. Newly added rules remain `draft` and still require clinician approval. Do not overwrite the original source snapshot. If new source text or a newer edition is needed, create a new `source_code`/version.

## D. Add clinical pathways — clinician work, not an LLM task

The MedlinePlus library explains individual tests. It does not determine which test a patient needs. A qualified clinical team must author one version-controlled recommendation definition per approved clinical pathway. Each definition must link to the exact approved excerpts that support it and must specify:

- intended population and jurisdiction (Bangladesh first);
- inclusion conditions and exclusions;
- test/discussion category and the clinical purpose;
- contraindications, special populations and safety-net advice;
- how to handle missing, old, conflicting or already-recorded results;
- whether the action is a patient discussion topic, clinician assessment or referral discussion (never an automatic order);
- source organisation, edition, section/page and effective dates;
- reviewer identity, review date, next review date and version.

The current rule engine requires explicit clinician-authored patient-context conditions. Model-attribution selectors are optional additional filters; a valid rule without attribution selectors can run when patient-context conditions match. Do not treat SHAP/Integrated Gradients attribution as medical evidence or as a clinical reason to order a test. Structured context and clinician-approved conditions determine eligibility; attribution remains optional explainability context. Do not author patient rules that make an attribution into a test indication.

For duplicate-test prevention, a clinician-authored rule may add a `duplicate_measurements` array. Each entry identifies a canonical measurement code and its clinician-selected freshness period, for example:

```json
{
  "duplicate_measurements": [
    { "code": "hba1c", "freshness_days": 180 },
    { "code": "creatinine", "freshness_days": 90 }
  ]
}
```

These values are examples of the rule format only, not recommended clinical intervals. A qualified reviewer must set the actual period for the specific test, source and patient population. A verified result inside that period suppresses the repeat discussion topic. If the verified result is undated or has a future/invalid timestamp, the engine also suppresses the topic because its age cannot be established. An older verified result does not block the rule. No freshness default is invented by the engine.

The assessment now stores allow-listed tri-state symptom flags, structured medical-history flags, family-history flags and medication history. Rules may use the approved context fields (for example `symptom_fatigue`, `known_diabetes`, and supported family-history flags). The current symptom vocabulary is deliberately bounded; new symptom keys require code/schema updates and clinical curation. Free-text chief concerns are stored for the patient record but are not passed to rule evaluation or used as retrieval query text. Medication names, doses and notes are not exposed to the rule engine; only patient-reported status and aggregate counts are available. Do not give free-text symptoms or medication names to the LLM and ask it to choose tests.

## E. Additional guideline sources to acquire and register

Priority sources to review for Bangladesh:

1. DGHS/NCDC National Guideline for Diabetes Mellitus 2023 and National Guideline on Hypertension, both listed on the official DGHS publications portal. Obtain written permission or confirm the existing government agreement explicitly covers machine-readable storage, internal retrieval, summarization, and B2G production use before importing the PDF text.
2. WHO HEARTS risk-based CVD management, HEARTS-D and WHO PEN. WHO says most publications are CC BY-NC-SA 3.0 IGO and permission is required for commercial uses. A government contract does not itself change the WHO publication licence. Obtain the appropriate permission or use only in a clearly non-commercial context accepted by WHO.
3. KDIGO 2024 CKD guideline: seek the current official version and permission terms before ingestion.
4. ADA Standards: do not ingest or mine without explicit written permission. The 2026 publication expressly restricts text/data mining and AI/ML reuse.
5. AASLD practice guidance: linking is permitted; systematic reproduction requires permission.
6. EASL–EASD–EASO MASLD 2024 guideline: open access under CC BY-NC; obtain commercial-use rights before B2G ingestion.

Record rights on each source row, not just in a project-level statement. The DHS dataset licence and medical-publication rights are separate records.

## F. Acceptance tests before patient display

- Retrieval returns only currently approved excerpts from an authorized source.
- Every discussion item links to at least one relevant source excerpt with a page/section and source URL.
- Empty or irrelevant evidence causes abstention.
- The LLM cannot create a new test or change rule eligibility; it only drafts wording for matched items.
- An LLM outage has no effect on predictions, rule selection or database commits.
- No personal identifiers or raw patient inputs are sent to the LLM.
- English and Bangla output are reviewed by native-speaking clinical reviewers.
- Create clinician-reviewed gold query sets for each of the seven diseases and for each supported language. Evaluate retrieval recall@k, precision@k, citation correctness, stale-source detection, wrong-jurisdiction retrieval and abstention. Do not use general LLM quality scores as a substitute for clinical validation.

## Known limitations

- This update adds a MedlinePlus downloader and an optional local LLM draft layer; it does not preload a corpus or clinical recommendation rules.
- The LLM draft is returned in the assessment API as `patient_explanation_draft` with `patient_visible: false`. The existing frontend is not changed to display it.
- The LLM is not a medical decision-maker and no foundation-model fine-tuning is performed.
- The current RAG engine remains dependent on clinician-authored definitions and its existing attribution gate until that clinical architecture is separately revised and validated.
- The downloader requires network access to MedlinePlus and should be rerun only as a controlled, versioned content refresh.
