# OneHealthNet v6.4 — Local clinical PDF inventory and manifest preparation

## What this update does

- Inspects PDFs in a local folder without writing to the database.
- Reports PDF metadata, SHA-256, page count, extractable-text coverage, image-only pages and a first-page preview.
- Builds separate JSON source manifests only for PDFs whose rights have been reviewed and marked `authorized` in a per-document registry.
- Splits extracted text by page and retains canonical source URL plus `#page=N` references.
- Prepares manifests for the existing v6.3 `app.ingest_guidelines` importer.
- Does not OCR scanned PDFs, create clinical recommendations, approve evidence or activate patient-facing content.
- Adds no database migration. It requires v6.3 schema/importer (Alembic head `c1638d9e2a10`).

## Important: dataset permission is not guideline permission

Permission to use DHS survey datasets does not by itself grant rights to copy, store, embed, retrieve or display text from separately published DGHS, WHO, KDIGO or other guideline PDFs. Confirm each exact PDF/version's licence or written permission for the intended B2G/commercial workflow. Do not mark an item `authorized` only because the PDF can be downloaded.

Known checks:

- MedlinePlus Medical Tests: NLM identifies this content as public domain with attribution. This source is already separately imported.
- WHO publications: WHO's publishing policy says its standard CC BY-NC-SA 3.0 IGO licence is non-commercial and permission is required for commercial use.
- KDIGO 2024 CKD guideline: the PDF states CC BY-NC-ND; KDIGO says it holds rights to its guidelines and handles reuse permissions case by case.
- Bangladesh National Guideline on Hypertension, 2nd edition (Nov 2023): its copyright page states commercial use and electronic distribution require publisher permission.
- Bangladesh National Guideline on Diabetes Mellitus: check the exact downloaded edition's copyright page and obtain a reuse basis; government-hosted availability alone is not proof of a text-mining/reproduction licence.

## Step 1 — Install the v6.4 overlay

Stop backend and frontend. Back up the complete project and SQLite database. Extract `OneHealthNet_Local_Clinical_PDF_Ingestion_v6_4.zip`, then run `Apply-Update-v6_4.ps1` with project root `C:\Mir\OneHealthNet`.

## Step 2 — Install PDF extraction dependency

```powershell
cd "C:\Mir\OneHealthNet\OneHealthNet System\backend"
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-pdf-ingestion.txt
```

## Step 3 — Inventory local PDFs (read-only)

```powershell
python -m app.inspect_clinical_pdf_folder "$env:USERPROFILE\Downloads\OneHealth Resources" --output-dir .\clinical_knowledge\pdf_inventory --recursive
```

Creates:

- `clinical_knowledge/pdf_inventory/pdf_inventory.csv`
- `clinical_knowledge/pdf_inventory/pdf_inventory.json`

This is a read-only inventory. Review filenames, title/version, page counts and extraction status. Image-only pages are reported; OCR is not performed.

## Step 4 — Prepare a per-document resource registry

Copy `clinical_knowledge/resource_registry.example.json` to `clinical_knowledge/resource_registry.json`.

For every PDF, enter the exact filename and metadata. Each publication/version needs its own stable `source_code` and canonical publisher URL. Do not combine different guideline publications into one source record.

Set `reuse_permission_status` to `authorized` only when that exact edition's licence or written permission covers text extraction, storage, embedding, retrieval and the intended B2G/commercial use. Use a real licence identifier or written permission reference in `permission_reference`. Do not place private correspondence or sensitive legal documents in the registry.

Until rights are confirmed, keep `reuse_permission_status` as `pending_verification`; the manifest tool will skip it.

## Step 5 — Prepare manifests (no database writes)

```powershell
python -m app.prepare_clinical_pdf_manifests `
  --pdf-folder "$env:USERPROFILE\Downloads\OneHealth Resources" `
  --registry .\clinical_knowledge\resource_registry.json `
  --output-dir .\clinical_knowledge\generated_pdf_manifests
```

Review each `READY` result. Inspect page text, file hash, skipped image pages and page/chunk references. If extraction is garbled, tables are lost or important pages are image-only, do not ingest that PDF yet. Use a rights-cleared accessible-text version or an authorized OCR workflow and review the output page by page.

## Step 6 — Import one rights-cleared PDF at a time

Only after the exact source's reuse rights and extraction quality are verified:

```powershell
python -m app.ingest_guidelines .\clinical_knowledge\generated_pdf_manifests\SOURCE_CODE.json
```

Replace `SOURCE_CODE.json` with one actual manifest. Import one source, inspect output and database status, then proceed to the next. The v6.3 importer preserves each page/chunk reference in `guideline_excerpt_references`. New sources and excerpts remain pending review.

Do not embed content until the source and excerpts have been reviewed and approved through the clinician workflow. Raw passages do not directly create patient-facing test/referral recommendations.

## What remains before recommendations are activated

1. Structured lab catalogue: canonical names, aliases, specimens, units, preparation, clinical purpose, sources and local availability.
2. Clinician-authored disease/symptom pathways and exclusions linked to exact evidence references.
3. Longitudinal lab-history, freshness and repeat-test checks.
4. Separate specialist-routing catalogue and urgency/red-flag rules.
5. Redesign current v5 recommendation rules so clinical criteria and patient context determine eligibility. Model risk/Integrated Gradients/SHAP may add context but must not be mandatory or substitute clinical indication triggers.
6. Clinician-reviewed English/Bangla evaluation set and silent-mode validation before patient-visible output.

Qwen can explain a selected, approved topic with citations. It must not invent tests, referrals, thresholds or treatment. Specialist routing must be rule-based and clinician-governed, not freely generated by the LLM.
