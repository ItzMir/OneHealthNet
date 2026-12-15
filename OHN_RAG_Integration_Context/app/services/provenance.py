"""Shared helpers for preserving source provenance in retrieved RAG evidence."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import GuidelineExcerptReference


def attach_reference_metadata(db: Session, evidence: list[dict]) -> list[dict]:
    """Attach all source occurrences for each canonical retrieved excerpt."""
    selected_ids = [row["excerpt_id"] for row in evidence]
    if not selected_ids:
        return evidence
    reference_rows = db.scalars(select(GuidelineExcerptReference).where(
        GuidelineExcerptReference.excerpt_id.in_(selected_ids)
    ).order_by(
        GuidelineExcerptReference.page_reference,
        GuidelineExcerptReference.section_title,
    )).all()
    references_by_excerpt: dict[str, list[dict[str, str]]] = {}
    for ref in reference_rows:
        references_by_excerpt.setdefault(ref.excerpt_id, []).append({
            "page_reference": ref.page_reference,
            "section_title": ref.section_title,
            "language": ref.language,
        })
    for evidence_row in evidence:
        refs = references_by_excerpt.get(evidence_row["excerpt_id"], [])
        if not refs and evidence_row.get("page_reference"):
            refs = [{
                "page_reference": evidence_row["page_reference"],
                "section_title": evidence_row.get("section_title") or "",
                "language": evidence_row.get("language") or "en",
            }]
        evidence_row["references"] = refs
        evidence_row["reference_count"] = len(refs)
    return evidence


