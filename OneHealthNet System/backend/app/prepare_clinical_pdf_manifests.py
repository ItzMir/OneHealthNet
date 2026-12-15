"""Create v6.3-compatible, provenance-preserving manifests from approved PDFs.

No database writes occur here. Each PDF becomes one GuidelineSource manifest;
page/chunk citations are retained and then imported through app.ingest_guidelines.
Only documents with explicit, per-document reuse_permission_status=authorized
and a concrete permission_reference are processed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any


def checksum_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def normalize_page(text: str) -> str:
    text = text.replace("\x00", " ")
    text = re.sub(r"(?<=[A-Za-z])[-\u00ad]\s*\n\s*(?=[A-Za-z])", "", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\s*\n\s*", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def split_chunks(text: str, max_chars: int, overlap: int) -> list[str]:
    text = normalize_page(text)
    if not text:
        return []
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + max_chars, len(text))
        if end < len(text):
            candidates = [text.rfind(mark, start, end) for mark in (". ", "; ", "? ", "! ")]
            boundary = max(candidates)
            if boundary > start + max_chars // 2:
                end = boundary + 1
        chunk = text[start:end].strip()
        if len(chunk) >= 80:
            chunks.append(chunk)
        if end >= len(text):
            break
        start = max(start + 1, end - overlap)
    return chunks


def validate_document(doc: dict[str, Any], root: Path) -> Path:
    required = (
        "file_name", "source_code", "title", "issuing_organization", "version",
        "jurisdiction", "source_url", "language", "license_note",
        "reuse_permission_status", "permission_reference", "permission_scope",
    )
    missing = [key for key in required if not str(doc.get(key, "")).strip()]
    if missing:
        raise ValueError(f"{doc.get('file_name', '<unknown>')}: missing fields: {', '.join(missing)}")
    source_code = str(doc["source_code"]).strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{1,99}", source_code) or ".." in source_code:
        raise ValueError(f"{doc['file_name']}: source_code must be 2-100 safe letters, numbers, dots, underscores or hyphens")
    if doc["reuse_permission_status"] != "authorized":
        raise ValueError(f"{doc['file_name']}: reuse status is not authorized; no manifest generated")
    ref = str(doc["permission_reference"]).strip()
    if len(ref) < 6 or ref.lower().startswith(("replace", "pending", "unknown", "tbd", "not checked")):
        raise ValueError(f"{doc['file_name']}: permission_reference must be a real licence identifier or written-permission reference")
    scope = str(doc["permission_scope"]).lower()
    required_terms = (("extract",), ("stor",), ("embed",), ("retriev",))
    missing_scope = [group[0] for group in required_terms if not any(term in scope for term in group)]
    if missing_scope:
        raise ValueError(f"{doc['file_name']}: permission_scope must explicitly cover extraction, storage, embedding and retrieval; missing: {missing_scope}")
    if not str(doc["source_url"]).startswith(("https://", "http://")):
        raise ValueError(f"{doc['file_name']}: source_url must be an http(s) URL")
    file_name = Path(str(doc["file_name"]))
    if file_name.is_absolute() or ".." in file_name.parts or len(file_name.parts) != 1:
        raise ValueError("file_name must be a file directly inside the PDF folder; path traversal is not allowed")
    pdf_path = (root / file_name.name).resolve()
    if pdf_path.parent != root or not pdf_path.is_file():
        raise ValueError(f"PDF not found directly inside folder: {pdf_path}")
    return pdf_path


def build_manifest(doc: dict[str, Any], pdf_path: Path, max_chars: int, overlap: int) -> dict[str, Any]:
    try:
        import pdfplumber
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("pdfplumber is missing. Install requirements-pdf-ingestion.txt") from exc

    excerpts = []
    pages_read = 0
    image_pages = []
    total_chars = 0
    with pdfplumber.open(str(pdf_path)) as pdf:
        for page_number, page in enumerate(pdf.pages, start=1):
            raw = page.extract_text(x_tolerance=2, y_tolerance=3) or ""
            cleaned = normalize_page(raw)
            if len(cleaned) < 40:
                image_pages.append(page_number)
                continue
            pages_read += 1
            total_chars += len(cleaned)
            for chunk_number, chunk in enumerate(split_chunks(cleaned, max_chars, overlap), start=1):
                page_url = str(doc["source_url"]).split("#", 1)[0] + f"#page={page_number}"
                excerpts.append({
                    "section_title": f"PDF page {page_number} · passage {chunk_number}",
                    "page_reference": page_url,
                    "language": str(doc["language"]).lower(),
                    "excerpt_text": chunk,
                })

    if not excerpts:
        raise ValueError(f"{pdf_path.name}: no extractable text. This may be scanned/image-only; OCR is not performed.")

    source = {
        "source_code": str(doc["source_code"]).strip(),
        "title": str(doc["title"]).strip(),
        "issuing_organization": str(doc["issuing_organization"]).strip(),
        "version": str(doc["version"]).strip(),
        "jurisdiction": str(doc["jurisdiction"]).strip(),
        "source_url": str(doc["source_url"]).strip(),
        "license_note": (str(doc["license_note"]).strip() + "; permission scope: " + str(doc["permission_scope"]).strip() + "; PDF SHA-256: " + checksum_file(pdf_path))[:500],
        "reuse_permission_status": "authorized",
        "permission_reference": str(doc["permission_reference"]).strip(),
    }
    return {
        "source": source,
        "excerpts": excerpts,
        "recommendations": [],
        "document_metadata": {
            "file_name": pdf_path.name,
            "file_sha256": checksum_file(pdf_path),
            "pages_with_extractable_text": pages_read,
            "pages_skipped_as_empty_or_image": image_pages,
            "total_extracted_characters": total_chars,
            "excerpt_count": len(excerpts),
            "extraction_method": "pdfplumber text layer; no OCR",
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare rights-cleared PDF manifests; no DB writes.")
    parser.add_argument("--pdf-folder", required=True)
    parser.add_argument("--registry", required=True, help="JSON registry with one metadata object per PDF")
    parser.add_argument("--output-dir", default="clinical_knowledge/generated_pdf_manifests")
    parser.add_argument("--max-chars", type=int, default=1300)
    parser.add_argument("--overlap", type=int, default=160)
    args = parser.parse_args()
    if not (500 <= args.max_chars <= 1800):
        raise SystemExit("--max-chars must be 500..1800")
    if not (0 <= args.overlap <= min(400, args.max_chars // 2)):
        raise SystemExit("--overlap must be 0..min(400, max_chars/2)")

    root = Path(args.pdf_folder).expanduser().resolve()
    if not root.is_dir():
        raise SystemExit(f"PDF folder not found: {root}")
    registry_path = Path(args.registry).resolve()
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    documents = registry.get("documents") or []
    if not documents:
        raise SystemExit("Registry must contain a non-empty 'documents' array.")

    output = Path(args.output_dir).resolve()
    output.mkdir(parents=True, exist_ok=True)
    seen_codes: set[str] = set()
    generated = 0
    for doc in documents:
        try:
            pdf_path = validate_document(doc, root)
            source_code = str(doc["source_code"]).strip()
            if source_code in seen_codes:
                raise ValueError(f"Duplicate source_code in registry: {source_code}")
            seen_codes.add(source_code)
            manifest = build_manifest(doc, pdf_path, args.max_chars, args.overlap)
            target = output / f"{source_code}.json"
            target.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
            generated += 1
            meta = manifest["document_metadata"]
            print(f"READY: {pdf_path.name} | pages={meta['pages_with_extractable_text']} | skipped_image_pages={len(meta['pages_skipped_as_empty_or_image'])} | excerpts={meta['excerpt_count']} | manifest={target}")
        except Exception as exc:
            print(f"SKIPPED: {doc.get('file_name', '<unknown>')} | {type(exc).__name__}: {exc}")

    print(f"\nManifests generated: {generated}/{len(documents)}")
    print("No database writes occurred. Each manifest is a separate source and remains pending review after ingestion.")
    print("Import each READY manifest only after verifying its source-specific reuse permission and extraction report.")


if __name__ == "__main__":
    main()
