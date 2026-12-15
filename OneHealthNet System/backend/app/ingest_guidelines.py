"""Import a curated, rights-cleared JSON manifest as pending review.

Identical excerpt text is stored once per source, but every distinct article /
section / language reference is preserved in guideline_excerpt_references.
The importer is idempotent and can be rerun to backfill references for content
that was imported by the older checksum-only importer.

Usage: python -m app.ingest_guidelines clinical_knowledge/manifest.json
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from sqlalchemy import select

from .db.models import (
    GuidelineExcerpt,
    GuidelineExcerptReference,
    GuidelineSource,
    RecommendationDefinition,
)
from .db.session import SessionLocal


def _excerpt_checksum(text: str) -> str:
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()


def _reference_values(item: dict, source_data: dict) -> tuple[str, str, str]:
    page_reference = str(item.get("page_reference") or source_data.get("source_url") or "").strip()
    section_title = str(item.get("section_title") or "").strip()
    language = str(item.get("language") or "en").strip().lower()
    if not page_reference:
        raise ValueError("Every excerpt must have a page_reference or the source must have a source_url.")
    if len(page_reference) > 1000:
        raise ValueError("page_reference exceeds 1000 characters.")
    if len(section_title) > 300:
        raise ValueError("section_title exceeds 300 characters.")
    if not language or len(language) > 8:
        raise ValueError("language must contain between 1 and 8 characters.")
    return page_reference, section_title, language


def _ensure_reference(
    db,
    excerpt_id: str,
    reference_values: tuple[str, str, str],
    *,
    source_is_approved: bool = False,
) -> bool:
    """Return True if a new citation reference was added; otherwise False."""
    page_reference, section_title, language = reference_values
    existing = db.scalar(select(GuidelineExcerptReference).where(
        GuidelineExcerptReference.excerpt_id == excerpt_id,
        GuidelineExcerptReference.page_reference == page_reference,
        GuidelineExcerptReference.section_title == section_title,
        GuidelineExcerptReference.language == language,
    ))
    if existing:
        return False
    if source_is_approved:
        raise ValueError(
            "Approved source is immutable: the manifest contains a new article/section reference. "
            "Create a reviewed source version rather than modifying approved provenance."
        )
    db.add(GuidelineExcerptReference(
        excerpt_id=excerpt_id,
        page_reference=page_reference,
        section_title=section_title,
        language=language,
    ))
    return True


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -m app.ingest_guidelines <manifest.json>")
    path = Path(sys.argv[1]).resolve()
    manifest = json.loads(path.read_text(encoding="utf-8"))
    source_data = manifest.get("source") or {}
    required = [
        "source_code", "title", "issuing_organization", "version",
        "jurisdiction", "license_note", "reuse_permission_status", "permission_reference",
    ]
    missing = [key for key in required if not source_data.get(key)]
    if missing:
        raise SystemExit("Missing source fields: " + ", ".join(missing))
    if source_data.get("reuse_permission_status") != "authorized":
        raise SystemExit("Refusing ingestion: source reuse_permission_status must be authorized.")
    permission_reference = str(source_data.get("permission_reference", "")).strip()
    if len(permission_reference) < 6 or permission_reference.lower().startswith(("replace", "pending", "unknown", "tbd")):
        raise SystemExit("Refusing ingestion: add a real license identifier or written-permission reference; placeholders are not accepted.")

    excerpts_data = manifest.get("excerpts") or []
    if not excerpts_data:
        raise SystemExit("At least one reviewed excerpt is required.")

    with SessionLocal() as db:
        source = db.scalar(select(GuidelineSource).where(GuidelineSource.source_code == source_data["source_code"]))
        approved_source_locked = False
        if source is None:
            source = GuidelineSource(
                source_code=source_data["source_code"], title=source_data["title"],
                issuing_organization=source_data["issuing_organization"], version=source_data["version"],
                jurisdiction=source_data["jurisdiction"], source_url=source_data.get("source_url"),
                license_note=source_data["license_note"],
                reuse_permission_status="authorized", permission_reference=source_data["permission_reference"],
                review_status="pending_review",
            )
            db.add(source)
            db.flush()
        elif source.reuse_permission_status != "authorized" or source.permission_reference != permission_reference:
            raise SystemExit("Existing source rights record differs. Create a new source version after permission is confirmed.")
        elif source.review_status == "approved":
            approved_source_locked = True

        excerpt_ids: list[str] = []
        new_excerpts = 0
        reused_excerpts = 0
        new_references = 0
        existing_references = 0

        for index, item in enumerate(excerpts_data):
            excerpt_text = str(item.get("excerpt_text", "")).strip()
            if not excerpt_text:
                raise SystemExit(f"Excerpt at index {index} has empty excerpt_text.")
            try:
                page_reference, section_title, language = _reference_values(item, source_data)
            except ValueError as exc:
                raise SystemExit(f"Invalid excerpt at index {index}: {exc}") from exc

            checksum = _excerpt_checksum(excerpt_text)
            existing = db.scalar(select(GuidelineExcerpt).where(
                GuidelineExcerpt.guideline_source_id == source.id,
                GuidelineExcerpt.checksum_sha256 == checksum,
            ))
            if existing:
                excerpt = existing
                reused_excerpts += 1
            else:
                if approved_source_locked:
                    raise SystemExit(
                        "Approved source is immutable: this manifest contains new excerpt text. "
                        "Create a new source_code/version for new source text."
                    )
                excerpt = GuidelineExcerpt(
                    guideline_source_id=source.id,
                    section_title=section_title or None,
                    page_reference=page_reference,
                    language=language,
                    excerpt_text=excerpt_text,
                    checksum_sha256=checksum,
                    review_status="pending_review",
                )
                db.add(excerpt)
                db.flush()
                new_excerpts += 1

            try:
                was_added = _ensure_reference(
                    db, excerpt.id, (page_reference, section_title, language),
                    source_is_approved=approved_source_locked,
                )
            except ValueError as exc:
                raise SystemExit(str(exc)) from exc
            if was_added:
                new_references += 1
            else:
                existing_references += 1
            excerpt_ids.append(excerpt.id)

        created_rules = []
        for item in manifest.get("recommendations", []):
            if not item.get("code") or not item.get("title_en") or not item.get("explanation_en"):
                raise SystemExit("Each recommendation requires code, title_en and explanation_en.")
            indexes = item.get("evidence_excerpt_indexes", [])
            if not indexes or any(not isinstance(i, int) or i < 0 or i >= len(excerpt_ids) for i in indexes):
                raise SystemExit(f"Recommendation {item['code']} must reference valid evidence_excerpt_indexes.")
            existing = db.scalar(select(RecommendationDefinition).where(RecommendationDefinition.code == item["code"]))
            if existing:
                raise SystemExit(f"Recommendation code already exists: {item['code']}")
            definition = RecommendationDefinition(
                code=item["code"], category=item.get("category", "clinician_discussion"),
                title_en=item["title_en"], title_bn=item.get("title_bn"),
                explanation_en=item["explanation_en"], explanation_bn=item.get("explanation_bn"),
                rule_conditions=item.get("rule_conditions", {}), guideline_source_id=source.id,
                evidence_excerpt_ids=[excerpt_ids[i] for i in indexes],
                safety_notes=item.get("safety_notes"), approval_status="draft",
                content_version=str(item.get("content_version", "1")),
            )
            db.add(definition)
            created_rules.append(definition.code)

        db.commit()
        unique_excerpt_count = len(set(excerpt_ids))
        print("Imported guideline manifest with provenance preserved.")
        print(f"Source: {source.source_code} [{source.id}] status={source.review_status}")
        print(f"Manifest entries: {len(excerpts_data)}")
        print(f"Unique excerpt records referenced: {unique_excerpt_count}")
        print(f"New excerpt records: {new_excerpts}; reused existing excerpt records: {reused_excerpts}")
        print(f"New article/section references: {new_references}; already-present references: {existing_references}")
        print(f"Draft recommendation rules: {', '.join(created_rules) if created_rules else 'none'}")
        print("Nothing is available to patients until source, excerpts and recommendation rules are separately approved.")


if __name__ == "__main__":
    main()
