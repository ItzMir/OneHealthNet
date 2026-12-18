"""Authenticated CLI for registering and reviewing guideline source rights.

This CLI records a rights decision separately from clinical source/excerpt/rule
approval. Registering a source always creates a pending rights record. A human
reviewer must separately verify the exact licence and allowed activities.
"""
from __future__ import annotations

import argparse
import getpass
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select

from .core.dependencies import get_user_roles
from .core.security import verify_password
from .db.models import AuditLog, GuidelineSource, User
from .db.rights_models import GuidelineSourceRights
from .db.session import SessionLocal
from .services.source_rights import (
    VALID_ACTIVITIES,
    VALID_CONTEXTS,
    evaluate_source_activity,
    normalize_license_identifier,
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _authenticate(db, email: str, required_roles: set[str]) -> User:
    normalized = email.strip().lower()
    user = db.scalar(select(User).where(User.email == normalized, User.deleted_at.is_(None)))
    if not user or not user.is_active:
        raise SystemExit("Active reviewer account was not found.")
    password = getpass.getpass(f"Password for {normalized}: ")
    if not verify_password(password, user.password_hash):
        raise SystemExit("Reviewer authentication failed.")
    roles = get_user_roles(db, user.id)
    if not roles.intersection(required_roles):
        raise SystemExit("Insufficient reviewer role. Required: " + ", ".join(sorted(required_roles)))
    return user


def _audit(db, actor: User, action: str, source: GuidelineSource, details: dict[str, Any]) -> None:
    db.add(AuditLog(
        actor_user_id=actor.id,
        action=action,
        resource_type="guideline_source",
        resource_id=source.id,
        metadata_json=details,
    ))


def cmd_register(args) -> None:
    payload = json.loads(Path(args.registry).expanduser().resolve().read_text(encoding="utf-8"))
    source_data = payload.get("source") or {}
    rights_data = payload.get("rights") or {}
    required = ("source_code", "title", "issuing_organization", "version", "jurisdiction", "source_url")
    missing = [key for key in required if not str(source_data.get(key, "")).strip()]
    if missing:
        raise SystemExit("Missing source fields: " + ", ".join(missing))
    if rights_data.get("rights_basis", "unknown") not in {
        "creative_commons", "public_domain", "written_permission",
        "institutional_agreement", "statutory_exception", "unknown",
    }:
        raise SystemExit("Unsupported rights_basis.")

    license_id = normalize_license_identifier(rights_data.get("license_identifier"))
    if rights_data.get("rights_basis") == "creative_commons" and not license_id:
        raise SystemExit("Creative Commons source must use one of the supported exact licence identifiers.")

    with SessionLocal() as db:
        actor = _authenticate(db, args.reviewer_email, {"platform_admin"})
        source = db.scalar(select(GuidelineSource).where(
            GuidelineSource.source_code == source_data["source_code"].strip()
        ))
        if source is None:
            source = GuidelineSource(
                source_code=source_data["source_code"].strip(),
                title=source_data["title"].strip(),
                issuing_organization=source_data["issuing_organization"].strip(),
                version=source_data["version"].strip(),
                jurisdiction=source_data["jurisdiction"].strip().upper(),
                source_url=source_data["source_url"].strip(),
                license_note=(source_data.get("license_note") or "").strip()[:500] or None,
                reuse_permission_status="pending_verification",
                review_status="pending_review",
            )
            db.add(source)
            db.flush()
        else:
            if source.review_status == "approved":
                raise SystemExit("Source is already clinically approved and immutable. Register a new source version instead.")
            for key in ("title", "issuing_organization", "version", "source_url"):
                supplied = str(source_data.get(key) or "").strip()
                current = str(getattr(source, key) or "").strip()
                if current and supplied and current != supplied:
                    raise SystemExit(f"Existing source field {key} differs. Use a new source_code/version or reconcile manually.")

        rights = db.scalar(select(GuidelineSourceRights).where(
            GuidelineSourceRights.guideline_source_id == source.id
        ))
        if rights and rights.rights_review_status in {"verified_limited", "verified_full"}:
            raise SystemExit("Rights record is already verified. Do not overwrite a reviewed rights decision.")
        if rights is None:
            rights = GuidelineSourceRights(guideline_source_id=source.id)
            db.add(rights)

        rights.rights_basis = rights_data.get("rights_basis", "unknown")
        rights.license_identifier = license_id
        rights.license_url = rights_data.get("license_url")
        rights.rights_holder = rights_data.get("rights_holder")
        rights.copyright_notice = rights_data.get("copyright_notice")
        rights.attribution_text = rights_data.get("attribution_text")
        rights.non_commercial = bool(license_id and "NC" in license_id)
        rights.share_alike_required = bool(license_id and "SA" in license_id)
        rights.no_derivatives = bool(license_id and "ND" in license_id)
        rights.third_party_material_status = rights_data.get("third_party_material_status", "not_reviewed")
        rights.third_party_exclusions_json = rights_data.get("third_party_exclusions", [])
        rights.activity_permissions_json = {}
        rights.rights_review_status = "pending_verification"
        rights.verified_deployment_context = "unknown"
        rights.permission_reference = rights_data.get("permission_reference")
        rights.review_note = args.note.strip()
        rights.reviewed_by_user_id = None
        rights.reviewed_at = None

        _audit(db, actor, "clinical.source_rights_recorded", source, {
            "rights_basis": rights.rights_basis,
            "license_identifier": rights.license_identifier,
            "license_url": rights.license_url,
            "status": "pending_verification",
            "review_note": args.note.strip(),
        })
        db.commit()
        print(f"Registered {source.source_code}; source review={source.review_status}; rights=pending_verification.")
        print("No source text was imported, embedded or made retrievable.")


def cmd_verify(args) -> None:
    activities = [item.strip() for item in args.activities.split(",") if item.strip()]
    if not activities or len(set(activities)) != len(activities) or any(item not in VALID_ACTIVITIES for item in activities):
        raise SystemExit("--activities must be a comma-separated list of unique supported activity names.")
    if args.context not in VALID_CONTEXTS or args.context == "unknown":
        raise SystemExit("Choose a known deployment context: noncommercial_public_benefit, commercial, or paid_b2g.")
    if len(args.note.strip()) < 10:
        raise SystemExit("A review note of at least 10 characters is required.")
    with SessionLocal() as db:
        actor = _authenticate(db, args.reviewer_email, {"platform_admin"})
        source = db.scalar(select(GuidelineSource).where(GuidelineSource.source_code == args.source_code))
        if source is None:
            raise SystemExit(f"Source not found: {args.source_code}")
        rights = db.scalar(select(GuidelineSourceRights).where(
            GuidelineSourceRights.guideline_source_id == source.id
        ))
        if rights is None:
            raise SystemExit("No rights record exists. Run the register command first.")
        if rights.rights_review_status in {"expired", "withdrawn", "restricted"}:
            raise SystemExit(f"Cannot verify a source currently marked {rights.rights_review_status}.")
        if rights.rights_basis == "creative_commons":
            if not rights.license_identifier or not rights.license_url or not rights.rights_holder or not rights.attribution_text:
                raise SystemExit("Creative Commons verification requires exact licence ID/URL, rights holder and attribution text.")
        if rights.rights_basis in {"written_permission", "institutional_agreement", "statutory_exception"}:
            reference = (args.permission_reference or rights.permission_reference or "").strip()
            if len(reference) < 6 or reference.lower().startswith(("replace", "pending", "unknown", "tbd", "todo")):
                raise SystemExit("This rights basis requires a real source-specific permission/legal-review reference.")

        rights.rights_review_status = "verified_limited"
        rights.verified_deployment_context = args.context
        rights.third_party_material_status = args.third_party_status
        rights.activity_permissions_json = {activity: "allowed" for activity in activities}
        rights.permission_reference = args.permission_reference or rights.permission_reference
        rights.review_note = args.note.strip()
        rights.reviewed_by_user_id = actor.id
        rights.reviewed_at = _now()

        decisions = [
            evaluate_source_activity(source, rights, activity, args.context)
            for activity in activities
        ]
        denied = [decision for decision in decisions if not decision.allowed]
        if denied:
            db.rollback()
            reasons = "\n".join(f"- {d.activity}: {d.reason}" for d in denied)
            raise SystemExit("Requested rights scope is not supported by the recorded licence:\n" + reasons)

        phrase = f"VERIFY-RIGHTS {source.source_code}"
        print(f"Source: {source.title}")
        print(f"Licence: {rights.license_identifier or rights.rights_basis}")
        print(f"Context: {args.context}")
        print(f"Activities: {', '.join(activities)}")
        if input(f"Confirm you checked the exact publication's licence notice, permitted activities and exclusions. Type '{phrase}': ") != phrase:
            db.rollback()
            raise SystemExit("Cancelled. No rights changes were committed.")

        _audit(db, actor, "clinical.source_rights_verified", source, {
            "rights_basis": rights.rights_basis,
            "license_identifier": rights.license_identifier,
            "rights_review_status": rights.rights_review_status,
            "deployment_context": args.context,
            "activities": activities,
            "third_party_material_status": rights.third_party_material_status,
            "permission_reference": rights.permission_reference,
            "review_note": args.note.strip(),
        })
        db.commit()
        print(f"Rights verified for {source.source_code}: {rights.rights_review_status}.")
        print("Clinical source, excerpt and recommendation-rule approvals remain separate.")


def cmd_list(args) -> None:
    with SessionLocal() as db:
        rows = db.execute(
            select(GuidelineSource, GuidelineSourceRights)
            .outerjoin(GuidelineSourceRights, GuidelineSourceRights.guideline_source_id == GuidelineSource.id)
            .order_by(GuidelineSource.source_code)
        ).all()
        context = current_deployment_context()
        activities = (
            "text_extraction", "full_text_storage", "embedding",
            "internal_retrieval", "excerpt_display",
        )
        for source, rights in rows:
            print(
                f"\n{source.source_code} | clinical_review={source.review_status} | "
                f"rights_review={getattr(rights, 'rights_review_status', 'no_record')} | "
                f"basis={getattr(rights, 'rights_basis', 'unknown')} | "
                f"licence={getattr(rights, 'license_identifier', None) or '-'}"
            )
            print(
                f"  current_context={context} | "
                f"verified_context={getattr(rights, 'verified_deployment_context', 'unknown')}"
            )
            print(
                "  activity_clearance: "
                + ", ".join(
                    f"{activity}={'yes' if can_source_activity(source, rights, activity, context) else 'no'}"
                    for activity in activities
                )
            )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="OneHealthNet source-rights registry and review tool")
    sub = parser.add_subparsers(dest="command", required=True)

    register = sub.add_parser("register", help="Register bibliographic metadata and pending rights")
    register.add_argument("--registry", required=True)
    register.add_argument("--reviewer-email", required=True)
    register.add_argument("--note", required=True)

    verify = sub.add_parser("verify", help="Verify a source-specific rights scope")
    verify.add_argument("--source-code", required=True)
    verify.add_argument("--reviewer-email", required=True)
    verify.add_argument("--context", choices=sorted(VALID_CONTEXTS - {"unknown"}), required=True)
    verify.add_argument("--activities", required=True)
    verify.add_argument("--third-party-status", choices=["not_reviewed", "reviewed_no_exclusions"], default="not_reviewed")
    verify.add_argument("--permission-reference")
    verify.add_argument("--note", required=True)

    sub.add_parser("list", help="List source and rights statuses")
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    dispatch = {"register": cmd_register, "verify": cmd_verify, "list": cmd_list}
    dispatch[args.command](args)


if __name__ == "__main__":
    main()
