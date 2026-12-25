# Clinical knowledge source register and review plan (v5)

This file identifies candidate sources; it does **not** grant copyright permissions or constitute clinical approval. Do not ingest full text or excerpts unless the relevant rights permit storing, embedding, retrieving and displaying the material in OneHealthNet, including commercial use if applicable.

| Topic | Candidate source | Currentness / known caveat | RAG action |
|---|---|---|---|
| Bangladesh diabetes | DGHS, *National Guideline on Diabetes Mellitus*, First Edition, July 2023 (listed in DGHS publications catalogue in Jan 2024) | Local relevance is high. No clear commercial/electronic reuse license was confirmed during this review. Obtain written permission or a documented reuse basis before importing text. | Candidate only; permission + clinician review required. |
| Bangladesh hypertension | DGHS, *National Guideline on Hypertension*, 2nd Edition, Nov 2023 | Its copyright notice expressly prohibits commercial use and electronic distribution without publisher permission. Do not ingest into a commercial RAG knowledge base without written permission. | Blocked pending written permission. |
| CVD primary care | WHO HEARTS technical package: risk-based CVD management, 13 July 2020 | Practical primary-care package; validate local adaptation and check the exact WHO reuse/license terms for the relevant document before excerpt ingestion. | Candidate; permission and clinician adaptation review required. |
| CKD | KDIGO 2024 CKD Evaluation and Management Guideline | Current main guideline; KDIGO's 2027 medication focused update has been through public review and is being revised, not final. Check for final release before future production updates. Verify reuse terms. | Candidate; permission and nephrologist review required. |
| Diabetes international | ADA Standards of Care 2026 | Updated annually. Do not assume that availability of slide decks grants unrestricted rights to reproduce all full-text guideline content. Verify text reuse rights. | Candidate; rights review required. |
| MASLD / liver | AASLD guidance and later AGA MASLD clinical pathways | Confirm latest approved update and local applicability. Verify licensing for any full text/excerpt. | Candidate; hepatology review required. |
| Lipids | ESC/EAS 2025 focused update and 2026 ACC/AHA dyslipidemia guidance | Guidance differs by jurisdiction and risk thresholds; clinician must select what applies to Bangladesh. Verify reuse. | Candidate; cardiology review required. |
| Bengali/English retrieval | `intfloat/multilingual-e5-small` embedding model | Model card lists 94 supported languages and reports Mr. TyDi Bengali retrieval results; benchmark on Bangladeshi clinical queries before patient use. | Retrieval component only, not a clinical source. |
| Metabolic syndrome | Select a current, explicit consensus standard | Avoid silently reusing old thresholds without clinical governance and population-context review. | Pending expert selection. |

## References checked
- DGHS publication catalogue: https://dghs.gov.bd/pages/publications (lists Bangladesh National Guideline on Diabetes Mellitus and National Guideline on Hypertension).
- WHO HEARTS: https://www.who.int/publications-detail-redirect/hearts-technical-package
- KDIGO 2024 CKD guideline and rights FAQ: https://kdigo.org/guidelines/cKD-Evaluation-and-Management/ and https://kdigo.org/faqs/
- Multilingual E5 small model card: https://huggingface.co/intfloat/multilingual-e5-small
- ADA Standards of Care 2026: https://diabetesjournals.org/care/issue/49/Supplement_1

## Minimum approval record
For each source, preserve publisher, exact edition/date, official URL, license or written permission reference, commercial-use scope, text-storage scope, excerpt-display scope, expiry/territory restrictions and a reviewer. Every excerpt needs accurate page/section provenance. Every recommendation rule must be approved by a qualified clinician with documented trigger, inclusion/exclusion criteria, safety notes, target population and evidence links.

## Evaluation before activation
Create a clinician-reviewed gold set with English and Bangla queries and cases. Measure Recall@k, Precision@k, nDCG@k, incorrect or outdated citation rate, unsupported suggestion rate (target 0), trigger sensitivity/specificity against adjudicated cases, and clinician override rate. Do not claim clinical accuracy from retrieval similarity scores. Test each language independently.
