"""Import clinician-authored clinical discussion rules as DRAFT records.

The importer never approves a source, excerpt or rule. The rule must link to
one source and to exact excerpt IDs from that source. Approval remains a
separate, clinician-only operation.

Usage: python -m app.import_clinical_rules clinical_knowledge/lab_test_rules.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from sqlalchemy import select

from .db.models import GuidelineExcerpt, GuidelineSource, RecommendationDefinition
from .db.session import SessionLocal
from .db.rights_models import GuidelineSourceRights
from .services.source_rights import can_source_activity
from .services.recommendation_engine import _ALLOWED_CATEGORIES, validate_recommendation_rule


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -m app.import_clinical_rules <rules.json>")
    path = Path(sys.argv[1]).resolve()
    payload = json.loads(path.read_text(encoding="utf-8"))
    source_code = str(payload.get("source_code") or "").strip()
    rules = payload.get("rules")
    if not source_code or not isinstance(rules, list) or not rules:
        raise SystemExit("Input must include source_code and a non-empty rules list.")

    with SessionLocal() as db:
        source = db.scalar(select(GuidelineSource).where(GuidelineSource.source_code == source_code))
        if source is None:
            raise SystemExit(f"Unknown source_code: {source_code}")
        rights = db.scalar(select(GuidelineSourceRights).where(
            GuidelineSourceRights.guideline_source_id == source.id
        ))
        if not can_source_activity(source, rights, "full_text_storage"):
            raise SystemExit("Cannot import rules: source rights do not permit storage for this deployment context.")

        prepared: list[RecommendationDefinition] = []
        seen_codes: set[str] = set()
        for index, item in enumerate(rules):
            if not isinstance(item, dict):
                raise SystemExit(f"Rule at index {index} must be an object.")
            code = str(item.get("code") or "").strip()
            category = str(item.get("category") or "").strip()
            title = str(item.get("title_en") or "").strip()
            explanation = str(item.get("explanation_en") or "").strip()
            safety_notes = str(item.get("safety_notes") or "").strip()
            rule_conditions = item.get("rule_conditions")
            evidence_ids = item.get("evidence_excerpt_ids")
            if not code or code in seen_codes:
                raise SystemExit(f"Rule at index {index} has an empty or duplicate code.")
            seen_codes.add(code)
            if category not in _ALLOWED_CATEGORIES:
                raise SystemExit(f"Rule {code} has an unsupported category.")
            if not title or not explanation or not safety_notes:
                raise SystemExit(f"Rule {code} requires title_en, explanation_en and safety_notes.")
            if not validate_recommendation_rule(rule_conditions):
                raise SystemExit(f"Rule {code} has an invalid rule_conditions object.")
            if not isinstance(evidence_ids, list) or not evidence_ids or any(not isinstance(value, str) for value in evidence_ids):
                raise SystemExit(f"Rule {code} must include a non-empty evidence_excerpt_ids list.")
            if len(set(evidence_ids)) != len(evidence_ids):
                raise SystemExit(f"Rule {code} contains duplicate evidence excerpt IDs.")
            found_ids = set(db.scalars(select(GuidelineExcerpt.id).where(
                GuidelineExcerpt.guideline_source_id == source.id,
                GuidelineExcerpt.id.in_(evidence_ids),
            )).all())
            if found_ids != set(evidence_ids):
                raise SystemExit(f"Rule {code} references an excerpt not belonging to source {source_code}.")
            if db.scalar(select(RecommendationDefinition.id).where(RecommendationDefinition.code == code)):
                raise SystemExit(f"Recommendation code already exists: {code}")
            prepared.append(RecommendationDefinition(
                code=code,
                category=category,
                title_en=title,
                title_bn=item.get("title_bn"),
                explanation_en=explanation,
                explanation_bn=item.get("explanation_bn"),
                rule_conditions=rule_conditions,
                guideline_source_id=source.id,
                evidence_excerpt_ids=evidence_ids,
                safety_notes=safety_notes,
                approval_status="draft",
                content_version=str(item.get("content_version") or "1"),
            ))
        db.add_all(prepared)
        db.commit()
        print(f"Imported {len(prepared)} draft clinical rule(s) for {source_code}.")
        print("Rules remain unavailable to patients until source, linked excerpts and each rule are separately approved.")


if __name__ == "__main__":
    main()
