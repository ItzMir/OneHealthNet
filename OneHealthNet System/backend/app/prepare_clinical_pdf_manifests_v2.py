"""Stage-2 clinical PDF extraction for OneHealthNet.

Extracts page-level text and tables, OCRs image-only pages when Tesseract is
available through PyMuPDF, and renders pages requiring visual review.
This tool creates STAGING manifests only. It never writes to the database,
approves sources/excerpts/rules, or creates clinical recommendation rules.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from pathlib import Path
from typing import Any

try:
    import fitz  # PyMuPDF
except ImportError as exc:  # pragma: no cover
    raise SystemExit("PyMuPDF is missing. Install with: python -m pip install PyMuPDF") from exc

try:
    import pdfplumber
except ImportError as exc:  # pragma: no cover
    raise SystemExit("pdfplumber is missing. Install with: python -m pip install pdfplumber") from exc


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def normalize_text(value: str) -> str:
    value = (value or "").replace("\x00", " ").replace("\u00ad", "")
    value = re.sub(r"(?<=[A-Za-z])-\s*\n\s*(?=[A-Za-z])", "", value)
    value = re.sub(r"[ \t]+", " ", value)
    value = re.sub(r"\s*\n\s*", "\n", value)
    value = re.sub(r"\n{3,}", "\n\n", value)
    return value.strip()


def clean_cell(value: Any) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def extract_page_tables(plumber_page) -> list[str]:
    """Return page tables as readable row-preserving text blocks."""
    rendered: list[str] = []
    try:
        tables = plumber_page.extract_tables(table_settings={
            "vertical_strategy": "lines", "horizontal_strategy": "lines",
            "intersection_tolerance": 5,
        }) or []
        # Borderless clinical tables are common; use text alignment as a fallback.
        if not tables:
            tables = plumber_page.extract_tables(table_settings={
                "vertical_strategy": "text", "horizontal_strategy": "text",
                "min_words_vertical": 2, "min_words_horizontal": 1,
            }) or []
    except Exception:
        tables = []
    for table_index, table in enumerate(tables, start=1):
        rows = []
        for row in table or []:
            cells = [clean_cell(cell) for cell in (row or [])]
            if any(cells):
                rows.append(" | ".join(cells))
        if rows:
            rendered.append(f"[TABLE {table_index}]\n" + "\n".join(rows) + "\n[/TABLE]")
    return rendered


def split_chunks(text: str, max_chars: int, overlap: int) -> list[str]:
    text = normalize_text(text)
    if not text:
        return []
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + max_chars, len(text))
        if end < len(text):
            candidates = [text.rfind(mark, start, end) for mark in ("\n\n", ". ", "; ", "? ", "! ")]
            boundary = max(candidates)
            if boundary > start + max_chars // 2:
                end = boundary + (2 if text[boundary:boundary + 2] == "\n\n" else 1)
        chunk = text[start:end].strip()
        if len(chunk) >= 50:
            chunks.append(chunk)
        if end >= len(text):
            break
        start = max(start + 1, end - overlap)
    return chunks


def load_registry(path: Path | None, pdf_files: list[Path], output_dir: Path) -> dict[str, dict]:
    """Load optional metadata; create a fill-in template when none exists."""
    registry_path = path or (output_dir / "pdf_source_registry.template.json")
    if registry_path.exists():
        payload = json.loads(registry_path.read_text(encoding="utf-8"))
        return {str(item.get("file_name", "")).strip(): item
                for item in payload.get("documents", []) if item.get("file_name")}
    template = {
        "instructions": (
            "Fill source title, issuing organization, version, jurisdiction and official source URL "
            "from each PDF title/copyright page or official issuing-body page. Do not guess. "
            "Confirm separately recorded reuse permission before database import."
        ),
        "documents": [],
    }
    for pdf in pdf_files:
        template["documents"].append({
            "file_name": pdf.name,
            "source_code": "PDF-" + sha256_file(pdf)[:12].upper(),
            "title": "", "issuing_organization": "", "version": "",
            "jurisdiction": "", "source_url": "", "language": "en",
            "review_notes": "Confirm title, issuer, edition/date, official URL and permission scope.",
        })
    registry_path.parent.mkdir(parents=True, exist_ok=True)
    registry_path.write_text(json.dumps(template, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Created metadata template: {registry_path}")
    return {}


def infer_stage_metadata(pdf: Path, meta: dict | None, pdf_metadata: dict) -> dict:
    meta = meta or {}
    title = str(meta.get("title") or pdf_metadata.get("title") or pdf.stem).strip()
    source_code = str(meta.get("source_code") or ("PDF-" + sha256_file(pdf)[:12].upper())).strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{1,99}", source_code) or ".." in source_code:
        raise ValueError(f"Unsafe source_code in metadata registry: {source_code!r}")
    return {
        "source_code": source_code,
        "title": title[:300],
        "issuing_organization": str(meta.get("issuing_organization") or "REVIEW_REQUIRED")[:180],
        "version": str(meta.get("version") or "REVIEW_REQUIRED")[:80],
        "jurisdiction": str(meta.get("jurisdiction") or "REVIEW_REQUIRED")[:80],
        "source_url": str(meta.get("source_url") or "").strip(),
        "license_note": "STAGING ONLY — confirm source metadata and reuse rights before import.",
        "reuse_permission_status": "pending_review",
        "permission_reference": "",
    }


def extract_pdf(pdf_path: Path, metadata: dict | None, output_dir: Path, review_dir: Path,
                *, max_chars: int, overlap: int, do_ocr: bool, ocr_language: str,
                ocr_dpi: int, min_text_chars: int) -> dict:
    file_hash = sha256_file(pdf_path)
    manifest_excerpts: list[dict] = []
    page_rows: list[dict] = []
    pages_with_text, pages_ocr, pages_needing_visual_review, embedded_image_pages = [], [], [], []

    with fitz.open(pdf_path) as doc, pdfplumber.open(str(pdf_path)) as plumber_pdf:
        single_page = len(doc) == 1
        pdf_meta = doc.metadata or {}
        source_data = infer_stage_metadata(pdf_path, metadata, pdf_meta)
        for index, page in enumerate(doc):
            page_number = index + 1
            extracted = normalize_text(page.get_text("text", sort=True) or "")
            extraction_method = "text_layer"
            ocr_error = ""
            table_blocks = extract_page_tables(plumber_pdf.pages[index])
            page_images = page.get_images(full=True) or []
            if page_images:
                embedded_image_pages.append(page_number)
            if len(extracted) < min_text_chars and do_ocr:
                try:
                    text_page = page.get_textpage_ocr(language=ocr_language, dpi=ocr_dpi, full=True)
                    ocr_text = normalize_text(page.get_text("text", textpage=text_page, sort=True) or "")
                    if len(ocr_text) > len(extracted):
                        extracted = ocr_text
                        extraction_method = "tesseract_ocr"
                    else:
                        ocr_error = "OCR returned no additional text."
                except Exception as exc:
                    ocr_error = f"{type(exc).__name__}: {exc}"[:500]
            combined_parts = ([extracted] if extracted else []) + table_blocks
            combined = normalize_text("\n\n".join(combined_parts))
            if len(combined) >= 40:
                pages_with_text.append(page_number)
            if extraction_method == "tesseract_ocr":
                pages_ocr.append(page_number)
            # Single-page protocols and pages containing raster figures require
            # visual review: text/OCR cannot reliably preserve flowchart branches.
            visual_review = bool(page_images) or single_page or len(combined) < 40
            if visual_review:
                pages_needing_visual_review.append(page_number)
                try:
                    image_path = review_dir / f"{pdf_path.stem}_page_{page_number:03d}.png"
                    image_path.parent.mkdir(parents=True, exist_ok=True)
                    page.get_pixmap(matrix=fitz.Matrix(1.35, 1.35), alpha=False).save(image_path)
                except Exception as exc:
                    ocr_error = (ocr_error + f"; render failed: {type(exc).__name__}: {exc}")[:800]
            page_rows.append({
                "page_number": page_number, "extraction_method": extraction_method,
                "character_count": len(combined), "table_count": len(table_blocks),
                "embedded_image_count": len(page_images), "needs_visual_review": visual_review,
                "ocr_or_render_note": ocr_error, "text": combined,
            })

    base_url = source_data.get("source_url") or f"localpdf://{pdf_path.name}"
    for page in page_rows:
        if not page["text"]:
            continue
        for chunk_number, chunk in enumerate(split_chunks(page["text"], max_chars, overlap), start=1):
            reference = f"{base_url.split('#', 1)[0]}#page={page['page_number']}"
            manifest_excerpts.append({
                "section_title": f"{source_data['title']} · PDF page {page['page_number']} · passage {chunk_number}"[:300],
                "page_reference": reference[:1000],
                "language": str((metadata or {}).get("language") or "en").lower()[:8],
                "excerpt_text": chunk,
            })

    report = {
        "file_name": pdf_path.name, "file_sha256": file_hash,
        "file_size_bytes": pdf_path.stat().st_size, "page_count": len(page_rows),
        "pages_with_extractable_text": len(pages_with_text), "pages_ocr": pages_ocr,
        "pages_needing_visual_review": pages_needing_visual_review,
        "pages_with_embedded_images": embedded_image_pages,
        "total_extracted_characters": sum(p["character_count"] for p in page_rows),
        "excerpt_count": len(manifest_excerpts), "ocr_requested": do_ocr,
        "status": "ok",
        "extraction_engine": "PyMuPDF + pdfplumber table extraction",
        "page_details": [{k: v for k, v in row.items() if k != "text"} for row in page_rows],
        "staging_only": True,
    }
    manifest = {
        "source": source_data,
        "excerpts": manifest_excerpts,
        "recommendations": [],
        "document_metadata": report,
        "workflow_status": "staging_only_not_importable",
        "review_flags": {
            "source_metadata_review_required": True, "reuse_permission_review_required": True,
            "clinical_excerpt_review_required": True, "flowchart_and_table_visual_review_required": True,
        },
    }
    target = output_dir / f"{source_data['source_code']}.staging.json"
    target.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    text_target = output_dir / f"{source_data['source_code']}.pages.txt"
    with text_target.open("w", encoding="utf-8") as stream:
        for page in page_rows:
            stream.write(f"\n\n{'=' * 24} PAGE {page['page_number']} [{page['extraction_method']}] {'=' * 24}\n")
            stream.write(page["text"] or "[NO EXTRACTABLE TEXT]")
            if page["ocr_or_render_note"]:
                stream.write("\n[NOTE: " + page["ocr_or_render_note"] + "]")
    (output_dir / f"{source_data['source_code']}.report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract clinical PDFs to staging manifests; no DB writes.")
    parser.add_argument("--pdf-folder", required=True)
    parser.add_argument("--output-dir", default="clinical_knowledge/pdf_stage2")
    parser.add_argument("--review-dir", default="clinical_knowledge/pdf_stage2_visual_review")
    parser.add_argument("--registry", default=None)
    parser.add_argument("--max-chars", type=int, default=1300)
    parser.add_argument("--overlap", type=int, default=160)
    parser.add_argument("--ocr", action="store_true")
    parser.add_argument("--ocr-language", default="eng")
    parser.add_argument("--ocr-dpi", type=int, default=220)
    parser.add_argument("--min-text-chars", type=int, default=80)
    args = parser.parse_args()
    if not 500 <= args.max_chars <= 1800:
        raise SystemExit("--max-chars must be between 500 and 1800.")
    if not 0 <= args.overlap <= min(400, args.max_chars // 2):
        raise SystemExit("--overlap is outside the supported range.")
    if not 120 <= args.ocr_dpi <= 400:
        raise SystemExit("--ocr-dpi must be between 120 and 400.")
    pdf_folder = Path(args.pdf_folder).expanduser().resolve()
    if not pdf_folder.is_dir():
        raise SystemExit(f"PDF folder not found: {pdf_folder}")
    pdf_files = sorted(p for p in pdf_folder.glob("*.pdf") if p.is_file())
    if not pdf_files:
        raise SystemExit(f"No PDF files found directly inside {pdf_folder}")
    output_dir = Path(args.output_dir).expanduser().resolve()
    review_dir = Path(args.review_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    review_dir.mkdir(parents=True, exist_ok=True)
    registry_path = Path(args.registry).expanduser().resolve() if args.registry else None
    registry = load_registry(registry_path, pdf_files, output_dir)
    reports = []
    for index, pdf in enumerate(pdf_files, start=1):
        print(f"\n[{index}/{len(pdf_files)}] Processing: {pdf.name}", flush=True)
        try:
            report = extract_pdf(pdf, registry.get(pdf.name), output_dir, review_dir,
                max_chars=args.max_chars, overlap=args.overlap, do_ocr=args.ocr,
                ocr_language=args.ocr_language, ocr_dpi=args.ocr_dpi,
                min_text_chars=args.min_text_chars)
            reports.append(report)
            print(f"  pages={report['page_count']} | text_pages={report['pages_with_extractable_text']} "
                  f"| OCR_pages={len(report['pages_ocr'])} "
                  f"| visual_review_pages={len(report['pages_needing_visual_review'])} "
                  f"| excerpts={report['excerpt_count']}")
        except Exception as exc:
            reports.append({"file_name": pdf.name, "status": "error",
                            "error": f"{type(exc).__name__}: {exc}"[:1000]})
            print(f"  ERROR: {type(exc).__name__}: {exc}")
    summary = {
        "pdf_folder": str(pdf_folder), "pdf_count": len(pdf_files),
        "processed_count": sum(1 for r in reports if r.get("excerpt_count") is not None),
        "failed_count": sum(1 for r in reports if r.get("status") == "error"),
        "total_pages": sum(int(r.get("page_count", 0)) for r in reports),
        "total_excerpts": sum(int(r.get("excerpt_count", 0)) for r in reports),
        "staging_only": True, "database_written": False, "sources_or_excerpts_approved": False,
        "reports": reports,
    }
    (output_dir / "STAGE2_EXTRACTION_SUMMARY.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["file_name", "page_count", "pages_with_extractable_text", "pages_ocr",
              "pages_needing_visual_review", "total_extracted_characters", "excerpt_count", "status", "error"]
    with (output_dir / "STAGE2_EXTRACTION_SUMMARY.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(reports)
    print("\n========== STAGE 2 COMPLETE ==========")
    print(f"PDFs processed: {summary['processed_count']}/{len(pdf_files)}")
    print(f"Pages: {summary['total_pages']} | Staging excerpts: {summary['total_excerpts']}")
    print(f"Visual-review images: {review_dir}")
    print(f"Summary: {output_dir / 'STAGE2_EXTRACTION_SUMMARY.json'}")
    print("IMPORTANT: staging only; nothing was imported, approved or made patient-visible.")
    if args.ocr and not any(r.get("pages_ocr") for r in reports):
        print("NOTE: no OCR pages were produced. Check that Tesseract and English data are installed and on PATH.")


if __name__ == "__main__":
    main()
