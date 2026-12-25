# CIDE PDF layout + context patch

This patch fixes the actual PDF-to-expanded-index path that produced `dev_rag_expanded_20261218_014916`.

## What changes

1. **PDF extraction:** replaces page-wide `get_text("text", sort=True)` flattening with PyMuPDF text blocks carrying bounding boxes. It detects a two-column gutter and reads each column top-to-bottom. Full-width blocks (titles/section headings) separate vertical bands.
2. **Tables:** keeps pdfplumber tables as typed table blocks and, where a table bounding box is available, removes overlapping text-layer blocks to avoid duplicate table prose. If the installed pdfplumber version cannot return a table box, the extraction report explicitly flags that limitation.
3. **Bibliography:** keeps bibliography text and page provenance in staging, but marks reference blocks `discovery_eligible=false`. Explicit references sections carry forward across pages until an appendix/acknowledgments/funding/data-availability type heading is encountered. Reference-like pages are detected conservatively; numbered clinical instructions are not treated as citations merely because they start with a number.
4. **Context/provenance:** every candidate passage carries block IDs, page, bounding box, column index, reading order, content type, before/after context, and `broader_source_context` made from actual adjacent text in the same column/content type.
5. **Discovery catalogue:** excludes explicitly ineligible/reference passages before disease retrieval, reports exclusion counts, and records adjacent context with each evidence item. Disease-specific retrieval remains **mention discovery**, not proof that a test is indicated for a disease or patient.

## What does not change

- The existing five active clinical rules.
- ML weights, feature order, preprocessing, leakage controls, API/model behavior.
- Database tables, migrations, patient-facing services, approval/rights status, or production guards.
- The existing `dev_rag_expanded_20261218_014916` index and Stage-2.1 audit outputs.
- No PDF content is deleted; bibliography is retained with an explicit exclusion flag.
- No database writes, source/excerpt approvals, test orders, or patient-visible outputs are created.

## Install and rebuild (Windows)

1. Extract this patch ZIP to a temporary folder, for example:
   `C:\Mir\OneHealthNet-Local\_CIDE_PDF_LAYOUT_CONTEXT_PATCH`
2. Open PowerShell (not Python) and run:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
& "C:\Mir\OneHealthNet-Local\_CIDE_PDF_LAYOUT_CONTEXT_PATCH\Install-And-Rebuild-CIDE.ps1"
```

The script assumes the paths previously used in the project:

- Research/source folder: `C:\Mir\OneHealthNet-Local`
- OneHealthNet app repository: `C:\Mir\OneHealthNet`
- Backend venv: `C:\Mir\OneHealthNet\OneHealthNet System\backend\.venv\Scripts\python.exe`
- Deduplicated PDFs: `C:\Mir\OneHealthNet-Local\pdf_unique_20261218_014916`
- Base RAG index: `C:\Mir\OneHealthNet\dev_rag`

It backs up the three source files before applying the patch and creates new timestamped output folders. It does not overwrite the existing expanded index or previous audit.

### Optional OCR

Run the same PowerShell command with `-Ocr` only if Tesseract OCR and its English language data are installed and available to PyMuPDF:

```powershell
& "C:\Mir\OneHealthNet-Local\_CIDE_PDF_LAYOUT_CONTEXT_PATCH\Install-And-Rebuild-CIDE.ps1" -Ocr
```

Without `-Ocr`, digital text layers are extracted normally and image-only pages remain flagged for visual review.

### If your checkout paths differ

Pass the two roots explicitly:

```powershell
& "C:\path\to\Install-And-Rebuild-CIDE.ps1" -ResearchRoot "C:\path\to\OneHealthNet-Local" -AppRepoRoot "C:\path\to\OneHealthNet"
```

## Expected outputs

- `pdf_stage2_layoutfix_<timestamp>` — new staging JSON manifests and page text.
- `pdf_stage2_layoutfix_visual_review_<timestamp>` — page renders requiring visual review.
- `dev_rag_expanded_layoutfix_<timestamp>` — new local-only E5 index.
- `cide_discovery_layoutfix_<timestamp>` — new Stage-1 discovery catalogue, if the existing local `app.dev_rag_stage1_evaluator` module is present.

The patcher also creates a timestamped `.cide_layout_patch_backup_<timestamp>` folder containing the original versions of the three files.

## Tests included

`test_cide_pdf_layout.py` covers two-column reading order, single-column ordering, reference-section carryover, appendix boundary handling, false-positive protection for numbered clinical instructions, and same-column context isolation. The PowerShell runner executes these tests before rebuilding.

## Important limitation

This patch fixes extraction, passage provenance/context, and Stage-1 discovery filtering. It does **not** turn a disease-specific co-mention into a validated investigation indication. The local Stage-2.1 rule-discovery implementation was not part of the uploaded builder source bundle, so this patch deliberately does not modify that separate file or regenerate/replace the existing Stage-2.1 audit. After reviewing the new Stage-1 catalogue, Stage-2.1 can be rerun using the existing local command in a separate output directory.
