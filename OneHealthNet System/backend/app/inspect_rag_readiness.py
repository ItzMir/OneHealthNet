"""Read-only clinical knowledge readiness report; does not inspect patient records."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
from sqlalchemy import select

from .db.models import GuidelineExcerpt, GuidelineSource, RecommendationDefinition
from .db.session import SessionLocal
from .services.recommendation_engine import validate_recommendation_rule


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--require-approved-rules", action="store_true")
    args = parser.parse_args()

    with SessionLocal() as db:
        sources = db.scalars(select(GuidelineSource).order_by(GuidelineSource.source_code)).all()
        definitions = db.scalars(select(RecommendationDefinition).order_by(RecommendationDefinition.code)).all()
        excerpt_rows = db.scalars(select(GuidelineExcerpt)).all()
        excerpts_by_source: dict[str, list[GuidelineExcerpt]] = {}
        for row in excerpt_rows:
            excerpts_by_source.setdefault(row.guideline_source_id, []).append(row)

        print("========== OneHealthNet Clinical RAG Readiness ==========")
        print(f"Sources: {len(sources)} | Excerpts: {len(excerpt_rows)} | Rules: {len(definitions)}")
        for source in sources:
            rows = excerpts_by_source.get(source.id, [])
            excerpt_status = Counter(row.review_status for row in rows)
            vector_count = sum(
                1 for row in rows
                if row.embedding_json and row.embedding_model
            )
            print("\nSOURCE", source.source_code)
            print(f"  review={source.review_status}; rights={source.reuse_permission_status}; jurisdiction={source.jurisdiction}")
            print(f"  excerpts={len(rows)}; approved={excerpt_status.get('approved', 0)}; pending={excerpt_status.get('pending_review', 0)}; vectors={vector_count}")

        rule_status = Counter(row.approval_status for row in definitions)
        print("\nRULE STATUS", dict(rule_status))
        ready_codes = []
        now = datetime.now(timezone.utc)
        for rule in definitions:
            if rule.approval_status != "approved":
                continue
            source = db.get(GuidelineSource, rule.guideline_source_id) if rule.guideline_source_id else None
            valid = validate_recommendation_rule(rule.rule_conditions or {})
            raw_evidence = rule.evidence_excerpt_ids or []
            evidence = set(raw_evidence) if isinstance(raw_evidence, list) else set()
            excerpt_map = {row.id: row for row in excerpt_rows if row.id in evidence}
            evidence_ok = bool(evidence) and len(excerpt_map) == len(evidence)
            if evidence_ok:
                evidence_ok = all(
                    item.guideline_source_id == rule.guideline_source_id and item.review_status == "approved"
                    for item in excerpt_map.values()
                )
            source_ok = False
            if source:
                starts = source.effective_from
                ends = source.effective_to
                if starts and starts.tzinfo is None:
                    starts = starts.replace(tzinfo=timezone.utc)
                if ends and ends.tzinfo is None:
                    ends = ends.replace(tzinfo=timezone.utc)
                source_ok = bool(
                    source.review_status == "approved"
                    and source.reuse_permission_status == "authorized"
                    and str(source.jurisdiction).upper() in {"BD", "GLOBAL", "INTL"}
                    and (starts is None or starts <= now)
                    and (ends is None or ends > now)
                )
            if valid and evidence_ok and source_ok:
                ready_codes.append(rule.code)
            else:
                print(f"BLOCKED RULE {rule.code}: schema={valid}; evidence={evidence_ok}; source={source_ok}")

        print(f"\nApproved rules with valid schema + approved linked evidence + approved authorized source: {len(ready_codes)}")
        for code in ready_codes:
            print("  READY", code)
        if not ready_codes:
            print("No patient-facing lab-test or care-discussion suggestions can be generated yet.")
        if args.require_approved_rules and not ready_codes:
            raise SystemExit(2)


if __name__ == "__main__":
    main()
