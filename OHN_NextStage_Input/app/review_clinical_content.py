"""Approve imported guideline material only after a human review.

Usage:
  python -m app.review_clinical_content --reviewer-email clinician@example.com --source-code BD-DGHS-DM-2024 --approve-source
  python -m app.review_clinical_content --reviewer-email clinician@example.com --source-code BD-DGHS-DM-2024 --approve-excerpts
  python -m app.review_clinical_content --reviewer-email clinician@example.com --source-code BD-DGHS-DM-2024 --approve-recommendations

A clinician role is required for excerpt/rule approval. Platform admins may
approve source metadata/licensing only. This CLI records the reviewer identity
but does not replace organizational clinical governance.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone

from sqlalchemy import select

from .core.dependencies import get_user_roles
from .db.models import GuidelineExcerpt, GuidelineSource, RecommendationDefinition, User
from .db.session import SessionLocal


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reviewer-email", required=True)
    parser.add_argument("--source-code", required=True)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--approve-source", action="store_true")
    action.add_argument("--approve-excerpts", action="store_true")
    action.add_argument("--approve-recommendations", action="store_true")
    args = parser.parse_args()

    with SessionLocal() as db:
        reviewer = db.scalar(select(User).where(User.email == args.reviewer_email.strip().lower()))
        source = db.scalar(select(GuidelineSource).where(GuidelineSource.source_code == args.source_code))
        if not reviewer or not source:
            raise SystemExit("Reviewer account or source code was not found.")
        roles = get_user_roles(db, reviewer.id)
        now = datetime.now(timezone.utc)

        if args.approve_source:
            if source.reuse_permission_status != "authorized" or not source.permission_reference:
                raise SystemExit("Cannot approve source: commercial/electronic reuse permission is not recorded as authorized.")
            if not roles.intersection({"platform_admin", "clinician"}):
                raise SystemExit("Only a platform administrator or clinician can review source metadata/licensing.")
            confirmation = input("Confirm that you checked the source's reuse/commercial license and provenance? Type YES: ")
            if confirmation != "YES":
                raise SystemExit("Cancelled.")
            source.review_status = "approved"
            source.reviewed_by_user_id = reviewer.id
            db.commit()
            print(f"Approved source metadata: {source.source_code}")
            return

        if "clinician" not in roles:
            raise SystemExit("A user with the clinician role is required for clinical evidence/rule approval.")
        if source.review_status != "approved":
            raise SystemExit("Approve source metadata/licensing first.")

        if args.approve_excerpts:
            excerpts = db.scalars(select(GuidelineExcerpt).where(
                GuidelineExcerpt.guideline_source_id == source.id,
                GuidelineExcerpt.review_status != "approved",
            )).all()
            if not excerpts:
                print("No pending excerpts found.")
                return
            confirmation = input(f"Confirm clinical review of {len(excerpts)} excerpts and their page/section references? Type YES: ")
            if confirmation != "YES":
                raise SystemExit("Cancelled.")
            for excerpt in excerpts:
                excerpt.review_status = "approved"
                excerpt.reviewed_by_user_id = reviewer.id
            db.commit()
            print(f"Approved {len(excerpts)} excerpts for {source.source_code}.")
            return

        definitions = db.scalars(select(RecommendationDefinition).where(
            RecommendationDefinition.guideline_source_id == source.id,
            RecommendationDefinition.approval_status != "approved",
        )).all()
        if not definitions:
            print("No draft recommendation rules found.")
            return
        excerpt_ids = {row.id for row in db.scalars(select(GuidelineExcerpt).where(
            GuidelineExcerpt.guideline_source_id == source.id,
            GuidelineExcerpt.review_status == "approved",
        )).all()}
        for definition in definitions:
            if not definition.evidence_excerpt_ids or not set(definition.evidence_excerpt_ids).issubset(excerpt_ids):
                raise SystemExit(f"Rule {definition.code} has missing or unapproved evidence excerpts.")
            conditions = definition.rule_conditions or {}
            from .services.recommendation_engine import _validate_patient_conditions
            allowed = {"disease_keys", "risk_levels_any", "attribution_features_any", "attribution_features_all", "attribution_direction", "minimum_abs_attribution", "patient_conditions"}
            if not conditions or set(conditions) - allowed or not conditions.get("disease_keys") or not _validate_patient_conditions(conditions.get("patient_conditions")):
                raise SystemExit(f"Rule {definition.code} has an invalid/empty condition schema.")
        confirmation = input(f"Confirm clinical review of {len(definitions)} recommendation rules, their triggers, exclusions and evidence? Type YES: ")
        if confirmation != "YES":
            raise SystemExit("Cancelled.")
        for definition in definitions:
            definition.approval_status = "approved"
            definition.reviewed_by_user_id = reviewer.id
            definition.reviewed_at = now
        db.commit()
        print(f"Approved {len(definitions)} rules for {source.source_code}.")


if __name__ == "__main__":
    main()
