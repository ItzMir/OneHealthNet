"""Read-only clinical knowledge readiness report; does not inspect patient records."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone

from sqlalchemy import select

from .db.models import GuidelineExcerpt, GuidelineSource, RecommendationDefinition
from .db.rights_models import GuidelineSourceRights
from .db.session import SessionLocal
from .services.recommendation_engine import validate_recommendation_rule
from .services.source_rights import can_source_activity, current_deployment_context, evaluate_source_activity

CONTENT_ACTIVITIES = (
    "text_extraction", "full_text_storage", "embedding",
    "internal_retrieval", "excerpt_display",
)
PATIENT_ACTIVITIES = ("internal_retrieval", "excerpt_display")
PATIENT_JURISDICTIONS = {"BD", "GLOBAL", "INTL"}


def _normalise_dt(value):
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _source_is_current(source, now):
    starts = _normalise_dt(source.effective_from)
    ends = _normalise_dt(source.effective_to)
    return (starts is None or starts <= now) and (ends is None or ends > now)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--require-approved-rules", action="store_true")
    args = parser.parse_args()
    deployment_context = current_deployment_context()

    with SessionLocal() as db:
        sources = db.scalars(select(GuidelineSource).order_by(GuidelineSource.source_code)).all()
        definitions = db.scalars(select(RecommendationDefinition).order_by(RecommendationDefinition.code)).all()
        excerpt_rows = db.scalars(select(GuidelineExcerpt)).all()
        rights_rows = db.scalars(select(GuidelineSourceRights)).all()
        rights_by_source = {row.guideline_source_id: row for row in rights_rows}
        excerpts_by_source: dict[str, list[GuidelineExcerpt]] = {}
        excerpts_by_id = {row.id: row for row in excerpt_rows}
        for row in excerpt_rows:
            excerpts_by_source.setdefault(row.guideline_source_id, []).append(row)

        print("========== OneHealthNet Clinical RAG Readiness ==========")
        print(f"Deployment context: {deployment_context}")
        print(f"Sources: {len(sources)} | Excerpts: {len(excerpt_rows)} | Rules: {len(definitions)}")
        print(f"Source-rights records: {len(rights_rows)}")
        now = datetime.now(timezone.utc)

        activity_counts = {activity: 0 for activity in CONTENT_ACTIVITIES}
        for source in sources:
            rights = rights_by_source.get(source.id)
            rows = excerpts_by_source.get(source.id, [])
            excerpt_status = Counter(row.review_status for row in rows)
            vector_count = sum(
                1 for row in rows
                if row.embedding_json and row.embedding_model
            )
            print("\nSOURCE", source.source_code)
            print(
                f"  clinical_review={source.review_status}; "
                f"legacy_reuse_status={source.reuse_permission_status}; "
                f"jurisdiction={source.jurisdiction}"
            )
            print(
                f"  rights_review={getattr(rights, 'rights_review_status', 'no_rights_record')}; "
                f"rights_basis={getattr(rights, 'rights_basis', 'unknown')}; "
                f"verified_context={getattr(rights, 'verified_deployment_context', 'unknown')}; "
                f"current_context={deployment_context}"
            )
            print(
                f"  excerpts={len(rows)}; clinically_approved={excerpt_status.get('approved', 0)}; "
                f"pending_review={excerpt_status.get('pending_review', 0)}; vectors={vector_count}"
            )
            for activity in CONTENT_ACTIVITIES:
                decision = evaluate_source_activity(source, rights, activity, deployment_context)
                activity_counts[activity] += int(decision.allowed)
                print(f"  rights[{activity}]={'ALLOW' if decision.allowed else 'DENY'}: {decision.reason}")

        print("\nACTIVITY-CLEARED SOURCE COUNTS")
        for activity, count in activity_counts.items():
            print(f"  {activity}: {count}/{len(sources)}")
        print("  Note: rights permission does not mean the source/excerpts/rules are clinically approved.")

        rule_status = Counter(row.approval_status for row in definitions)
        print("\nRULE STATUS", dict(rule_status))
        ready_codes = []
        for rule in definitions:
            if rule.approval_status != "approved":
                continue

            source = db.get(GuidelineSource, rule.guideline_source_id) if rule.guideline_source_id else None
            schema_ok = validate_recommendation_rule(rule.rule_conditions or {})
            raw_evidence = rule.evidence_excerpt_ids or []
            evidence_ids = set(raw_evidence) if isinstance(raw_evidence, list) else set()
            evidence_rows = [excerpts_by_id.get(item) for item in evidence_ids]
            evidence_ok = bool(evidence_ids) and len(evidence_rows) == len(evidence_ids)
            if evidence_ok:
                evidence_ok = all(
                    item is not None
                    and item.guideline_source_id == rule.guideline_source_id
                    and item.review_status == "approved"
                    and bool((item.excerpt_text or "").strip())
                    for item in evidence_rows
                )

            rights = rights_by_source.get(source.id) if source else None
            rights_retrieval_ok = bool(
                source and can_source_activity(source, rights, "internal_retrieval", deployment_context)
            )
            rights_display_ok = bool(
                source and can_source_activity(source, rights, "excerpt_display", deployment_context)
            )
            source_review_ok = bool(
                source
                and source.review_status == "approved"
                and str(source.jurisdiction).upper() in PATIENT_JURISDICTIONS
                and _source_is_current(source, now)
            )
            source_ok = source_review_ok and rights_retrieval_ok and rights_display_ok

            if schema_ok and evidence_ok and source_ok:
                ready_codes.append(rule.code)
            else:
                print(
                    f"BLOCKED RULE {rule.code}: schema={schema_ok}; "
                    f"exact_approved_evidence={evidence_ok}; "
                    f"source_review_current_in_scope={source_review_ok}; "
                    f"rights_internal_retrieval={rights_retrieval_ok}; "
                    f"rights_excerpt_display={rights_display_ok}"
                )

        print(
            "\nApproved rules with valid schema + exact approved evidence + "
            f"approved current source + retrieval/display rights: {len(ready_codes)}"
        )
        for code in ready_codes:
            print("  READY", code)
        if not ready_codes:
            print("No patient-facing lab-test or care-discussion suggestions can be generated yet.")
        if args.require_approved_rules and not ready_codes:
            raise SystemExit(2)


if __name__ == "__main__":
    main()
