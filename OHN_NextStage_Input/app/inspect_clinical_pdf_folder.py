"""Inventory local clinical guideline PDFs without importing them.

This command is deliberately read-only. It reports page/text coverage and
basic PDF metadata. It does not decide reuse rights, create rules, or write to
OneHealthNet's database.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import Any


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def inspect_pdf(path: Path) -> dict[str, Any]:
    try:
        import pdfplumber
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise RuntimeError("pdfplumber is missing. Install requirements-pdf-ingestion.txt") from exc

    result: dict[str, Any] = {
        "file_name": path.name,
        "file_path": str(path.resolve()),
        "file_size_bytes": path.stat().st_size,
        "sha256": sha256_file(path),
        "pdf_title_metadata": "",
        "pdf_author_metadata": "",
        "page_count": 0,
        "text_pages": 0,
        "empty_or_image_pages": 0,
        "total_extracted_characters": 0,
        "first_page_preview": "",
        "status": "ok",
        "error": "",
    }
    try:
        with pdfplumber.open(str(path)) as pdf:
            result["page_count"] = len(pdf.pages)
            metadata = pdf.metadata or {}
            result["pdf_title_metadata"] = str(metadata.get("Title") or "")[:500]
            result["pdf_author_metadata"] = str(metadata.get("Author") or "")[:300]
            for page_number, page in enumerate(pdf.pages, start=1):
                text = (page.extract_text(x_tolerance=2, y_tolerance=3) or "").strip()
                chars = len(text)
                result["total_extracted_characters"] += chars
                if chars >= 40:
                    result["text_pages"] += 1
                else:
                    result["empty_or_image_pages"] += 1
                if page_number == 1:
                    result["first_page_preview"] = " ".join(text.split())[:900]
        if result["page_count"] == 0:
            result["status"] = "empty_pdf"
        elif result["text_pages"] == 0:
            result["status"] = "no_extractable_text_possible_scan_or_image_pdf"
        elif result["empty_or_image_pages"]:
            result["status"] = "partial_text_review_image_pages"
    except Exception as exc:  # corrupt/encrypted/unsupported PDFs
        result["status"] = "error"
        result["error"] = f"{type(exc).__name__}: {exc}"[:1000]
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Inventory PDFs in a folder; no DB writes.")
    parser.add_argument("folder", help="Folder containing the downloaded PDFs")
    parser.add_argument("--output-dir", default="clinical_knowledge/pdf_inventory")
    parser.add_argument("--recursive", action="store_true", help="Include subfolders")
    args = parser.parse_args()

    folder = Path(args.folder).expanduser().resolve()
    if not folder.is_dir():
        raise SystemExit(f"PDF folder does not exist: {folder}")
    pattern = "**/*.pdf" if args.recursive else "*.pdf"
    files = sorted(p for p in folder.glob(pattern) if p.is_file())
    if not files:
        raise SystemExit(f"No PDF files found in {folder} (recursive={args.recursive}).")

    rows = []
    for index, file in enumerate(files, start=1):
        item = inspect_pdf(file)
        rows.append(item)
        print(f"[{index}/{len(files)}] {file.name}: {item['status']} | pages={item['page_count']} | text_pages={item['text_pages']} | chars={item['total_extracted_characters']}")

    output_dir = Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "pdf_inventory.json"
    csv_path = output_dir / "pdf_inventory.csv"
    json_path.write_text(json.dumps({"folder": str(folder), "pdf_count": len(rows), "files": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["file_name", "file_path", "file_size_bytes", "sha256", "pdf_title_metadata", "pdf_author_metadata", "page_count", "text_pages", "empty_or_image_pages", "total_extracted_characters", "status", "error", "first_page_preview"]
    with csv_path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    print("\nInventory complete. No medical text was imported and no database was changed.")
    print(f"JSON: {json_path}")
    print(f"CSV : {csv_path}")
    print("Review rights and document versions separately before creating any ingestion manifest.")


if __name__ == "__main__":
    main()
