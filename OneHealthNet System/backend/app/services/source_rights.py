"""Central, conservative source-rights policy for clinical evidence content.

This is an operational policy engine, not legal advice. A recognized licence
identifier alone never activates a source: a reviewer must record a verified
rights-review state. Clinical source, excerpt and rule approval remain separate.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from ..core.config import get_settings

VERIFIED_STATES = {"verified_limited", "verified_full"}
VALID_CONTEXTS = {
    "noncommercial_public_benefit", "commercial", "paid_b2g", "unknown"
}
VALID_ACTIVITIES = {
    "metadata_inventory",
    "local_pdf_storage",
    "text_extraction",
    "ocr",
    "full_text_storage",
    "embedding",
    "internal_retrieval",
    "excerpt_display",
    "translation",
    "summarization",
    "full_document_redistribution",
    "public_distribution",
    "commercial_use",
    "paid_b2g",
}

# The profiles describe licence-level permissions only. Source-specific
# exclusions, licence notices, third-party material and deployment context
# are still checked separately below.
LICENSE_PROFILES: dict[str, dict[str, bool]] = {
    "CC-BY-4.0": {"nc": False, "nd": False, "sa": False},
    "CC-BY-SA-4.0": {"nc": False, "nd": False, "sa": True},
    "CC-BY-NC-4.0": {"nc": True, "nd": False, "sa": False},
    "CC-BY-NC-SA-4.0": {"nc": True, "nd": False, "sa": True},
    "CC-BY-ND-4.0": {"nc": False, "nd": True, "sa": False},
    "CC-BY-NC-ND-4.0": {"nc": True, "nd": True, "sa": False},
    "CC-BY-3.0-IGO": {"nc": False, "nd": False, "sa": False},
    "CC-BY-NC-SA-3.0-IGO": {"nc": True, "nd": False, "sa": True},
}

LICENSE_ALIASES = {
    "CC BY 4.0": "CC-BY-4.0",
    "CC BY-SA 4.0": "CC-BY-SA-4.0",
    "CC BY-NC 4.0": "CC-BY-NC-4.0",
    "CC BY-NC-SA 4.0": "CC-BY-NC-SA-4.0",
    "CC BY-ND 4.0": "CC-BY-ND-4.0",
    "CC BY-NC-ND 4.0": "CC-BY-NC-ND-4.0",
    "CC BY 3.0 IGO": "CC-BY-3.0-IGO",
    "CC BY-NC-SA 3.0 IGO": "CC-BY-NC-SA-3.0-IGO",
    "CC-BY-NC-SA-3.0-IGO": "CC-BY-NC-SA-3.0-IGO",
}

@dataclass(frozen=True)
class RightsDecision:
    allowed: bool
    activity: str
    reason: str
    licence: str | None = None
    conditions: tuple[str, ...] = ()


def normalize_license_identifier(value: str | None) -> str | None:
    if not value:
        return None
    raw = value.strip()
    if raw in LICENSE_ALIASES:
        return LICENSE_ALIASES[raw]
    normalized = re.sub(r"[^A-Z0-9]+", "-", raw.upper()).strip("-")
    normalized = normalized.replace("-3-0-IGO", "-3.0-IGO").replace("-4-0", "-4.0")
    normalized = normalized.replace("CC-BY-NC-SA-3.0-IGO", "CC-BY-NC-SA-3.0-IGO")
    normalized = normalized.replace("CC-BY-3.0-IGO", "CC-BY-3.0-IGO")
    return normalized if normalized in LICENSE_PROFILES else None


def current_deployment_context() -> str:
    # Read through the same Pydantic settings source as the rest of the app so
    # the backend .env file is honoured; raw os.getenv would miss dotenv values.
    value = str(get_settings().CLINICAL_RAG_DEPLOYMENT_CONTEXT or "unknown").strip().lower()
    return value if value in VALID_CONTEXTS else "unknown"


def _legacy_approved(source: Any, activity: str, context: str) -> RightsDecision | None:
    """Compatibility path for sources already approved by the legacy Stage 4.

    It preserves existing non-commercial patient guidance only where the old
    workflow had both approved source status and an explicit authorization.
    It does not infer commercial or paid-B2G rights.
    """
    if getattr(source, "review_status", None) != "approved":
        return None
    if getattr(source, "reuse_permission_status", None) != "authorized":
        return None
    if not getattr(source, "permission_reference", None):
        return None
    if activity in {"commercial_use", "paid_b2g", "full_document_redistribution", "public_distribution"}:
        return RightsDecision(False, activity, "Legacy rights records do not establish this activity.")
    if context != "noncommercial_public_benefit":
        return RightsDecision(
            False, activity,
            "Legacy rights records are usable only in an explicitly configured non-commercial public-benefit deployment.",
        )
    return RightsDecision(True, activity, "Allowed by the pre-existing approved legacy source-rights record.")


def evaluate_source_activity(
    source: Any,
    rights: Any | None,
    activity: str,
    deployment_context: str | None = None,
) -> RightsDecision:
    if activity not in VALID_ACTIVITIES:
        return RightsDecision(False, activity, "Unknown source activity; default deny.")
    if activity == "metadata_inventory":
        return RightsDecision(True, activity, "Basic bibliographic metadata inventory is allowed.")

    context = deployment_context or current_deployment_context()
    if context not in VALID_CONTEXTS:
        context = "unknown"

    if rights is None:
        legacy = _legacy_approved(source, activity, context)
        return legacy or RightsDecision(
            False, activity,
            "No verified source-rights record exists. Metadata may be inventoried, but content processing is not cleared."
        )

    status = getattr(rights, "rights_review_status", "pending_verification")
    if status not in VERIFIED_STATES:
        return RightsDecision(False, activity, f"Source-rights status is {status}; content activity is not cleared.")

    if context == "unknown":
        return RightsDecision(False, activity, "The current deployment context is unknown; content activity is not cleared.")
    verified_context = getattr(rights, "verified_deployment_context", "unknown")
    if verified_context != context:
        return RightsDecision(
            False, activity,
            f"Rights were verified for deployment context '{verified_context}', not the current context '{context}'.",
        )

    basis = getattr(rights, "rights_basis", "unknown")
    license_id = normalize_license_identifier(getattr(rights, "license_identifier", None))
    conditions: list[str] = []

    if basis == "creative_commons":
        if not license_id:
            return RightsDecision(False, activity, "Creative Commons licence is missing or unsupported.")
        profile = LICENSE_PROFILES[license_id]
        if profile["nc"]:
            if context != "noncommercial_public_benefit":
                return RightsDecision(
                    False, activity,
                    "This licence has a NonCommercial restriction; the deployment context is not confirmed non-commercial.",
                    license_id,
                )
            conditions.append("NonCommercial: use only in a qualifying non-commercial context.")
        if profile["sa"]:
            conditions.append("ShareAlike: distributed adaptations must use the same or a compatible licence.")
        if profile["nd"]:
            if activity in {"embedding", "internal_retrieval", "excerpt_display", "translation", "summarization"}:
                return RightsDecision(False, activity, "NoDerivatives licence: this transformation or excerpt use is not cleared by this policy.", license_id)

        # Licence-level defaults. Full-source republication is kept separately
        # disabled; an open licence is not a reason to redistribute the entire
        # publisher PDF where third-party elements may be present.
        allowed = activity in {
            "local_pdf_storage", "text_extraction", "ocr", "full_text_storage",
            "embedding", "internal_retrieval", "excerpt_display", "translation", "summarization",
        }
        if activity in {"commercial_use", "paid_b2g"}:
            allowed = not profile["nc"]
        if activity in {"full_document_redistribution", "public_distribution"}:
            allowed = False

    elif basis == "public_domain":
        allowed = activity not in {"full_document_redistribution", "public_distribution"}
        conditions.append("Verify that all included third-party material is also public domain or separately cleared.")
    elif basis in {"written_permission", "institutional_agreement", "statutory_exception"}:
        allowed = False  # Explicit activity scope below is mandatory.
        conditions.append("Only individually documented permission/exception activities are enabled.")
    else:
        return RightsDecision(False, activity, "Unknown rights basis; default deny.", license_id)

    explicit = getattr(rights, "activity_permissions_json", None) or {}
    explicit_value = explicit.get(activity) if isinstance(explicit, dict) else None
    if explicit_value != "allowed":
        status_text = explicit_value or "not_in_verified_scope"
        return RightsDecision(False, activity, f"Source-specific activity status is {status_text}.", license_id, tuple(conditions))
    # Explicit permission can enable scoped written permission, but cannot
    # override an express Creative Commons restriction.
    if basis in {"written_permission", "institutional_agreement", "statutory_exception"}:
        allowed = True

    # Rights for content are not the same as rights for third-party material.
    # Staging/extraction may proceed after licence review, but clinical
    # retrieval and display require a documented third-party review.
    third_party_status = getattr(rights, "third_party_material_status", "not_reviewed")
    if activity in {"embedding", "internal_retrieval", "excerpt_display", "translation", "summarization"}:
        if third_party_status != "reviewed_no_exclusions":
            return RightsDecision(False, activity, "Third-party material has not been cleared for embedding/retrieval/display.", license_id, tuple(conditions))

    if not allowed:
        return RightsDecision(False, activity, "The recorded licence/permission does not clear this activity.", license_id, tuple(conditions))
    return RightsDecision(True, activity, "Activity is within the verified source-rights scope.", license_id, tuple(conditions))


def can_source_activity(
    source: Any,
    rights: Any | None,
    activity: str,
    deployment_context: str | None = None,
) -> bool:
    return evaluate_source_activity(source, rights, activity, deployment_context).allowed
