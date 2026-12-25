"""Import one PDF as pending excerpts after source-specific rights checks.

Source metadata and rights must already exist in the database. This importer
never grants rights, approves sources/excerpts, embeds content or creates rules.
For the richer OCR/table/page-review workflow, use
`app.prepare_clinical_pdf_manifests_v3` followed by `app.ingest_guidelines`.
"""
from __future__ import annotations

import argparse
import hashlib
import re
from pathlib import Path

import pdfplumber
from sqlalchemy import select

from .db.models import GuidelineExcerpt, GuidelineSource
from .db.rights_models import GuidelineSourceRights
from .db.session import SessionLocal
from .services.source_rights import can_source_activity


def chunks_for_page(text: str, max_chars: int = 1100, overlap: int = 160) -> list[str]:
    text = re.sub(r"\s+", " ", (text or "")).strip()
    if not text:
        return []
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + max_chars, len(text))
        if end < len(text):
            boundary = max(
                text.rfind(". ", start, end), text.rfind("; ", start, end),
                text.rfind("? ", start, end), text.rfind("! ", start, end),
            )
            if boundary > start + max_chars // 2:
                end = boundary + 1
        piece = text[start:end].strip()
        if len(piece) >= 40:
            chunks.append(piece)
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return chunks


def main() -> None:
    parser = argparse.ArgumentParser(description="Rights-aware single-PDF importer; no approvals or embeddings.")
    parser.add_argument("pdf")
    parser.add_argument("--source-code", required=True)
    parser.add_argument("--language", default="en")
    parser.add_argument("--max-chars", type=int, default=1100)
    args = parser.parse_args()
    pdf_file = Path(args.pdf).expanduser().resolve()
    if not pdf_file.is_file():
        raise SystemExit(f"PDF not found: {pdf_file}")
    if not 400 <= args.max_chars <= 1800:
        raise SystemExit("--max-chars must be 400..1800")
    if not args.language.strip() or len(args.language.strip()) > 8:
        raise SystemExit("--language must contain 1..8 characters")

    with SessionLocal() as db:
        source = db.scalar(select(GuidelineSource).where(GuidelineSource.source_code == args.source_code))
        if source is None:
            raise SystemExit("Source is not registered. Register metadata and verify its rights first.")
        rights = db.scalar(select(GuidelineSourceRights).where(
            GuidelineSourceRights.guideline_source_id == source.id
        ))
        for activity in ("text_extraction", "full_text_storage"):
            if not can_source_activity(source, rights, activity):
                raise SystemExit(f"Source rights do not permit {activity} in the configured deployment context.")

        page_chunks: list[tuple[int, str]] = []
        with pdfplumber.open(str(pdf_file)) as pdf:
            for page_number, page in enumerate(pdf.pages, start=1):
                page_text = page.extract_text(x_tolerance=2, y_tolerance=3) or ""
                for chunk in chunks_for_page(page_text, args.max_chars):
                    page_chunks.append((page_number, chunk))
        if not page_chunks:
            raise SystemExit("No extractable text was found. Use the rights-aware Stage 3 tool with reviewed OCR if appropriate.")

        checksum = hashlib.sha256(pdf_file.read_bytes()).hexdigest()
        created = 0
        reused = 0
        for page_number, chunk in page_chunks:
            chunk_hash = hashlib.sha256(chunk.strip().encode("utf-8")).hexdigest()
            existing = db.scalar(select(GuidelineExcerpt).where(
                GuidelineExcerpt.guideline_source_id == source.id,
                GuidelineExcerpt.checksum_sha256 == chunk_hash,
            ))
            if existing:
                reused += 1
                continue
            page_url = (source.source_url or "").split("#", 1)[0]
            page_reference = f"{page_url}#page={page_number}" if page_url else str(page_number)
            db.add(GuidelineExcerpt(
                guideline_source_id=source.id,
                section_title=f"PDF page {page_number}",
                page_reference=page_reference,
                language=args.language.strip().lower(),
                excerpt_text=chunk,
                checksum_sha256=chunk_hash,
                review_status="pending_review",
            ))
            created += 1
        db.commit()
        print(f"Imported {created} new pending excerpts; reused {reused}; extracted chunks={len(page_chunks)}.")
        print(f"Source={source.source_code}; source_review={source.review_status}; PDF_SHA256={checksum}")
        print("No rights status, source approval, excerpt approval, embedding or patient visibility was changed.")


if __name__ == "__main__":
    main()
