"""Evidence-gated recommendation engine for OneHealthNet.

Clinical eligibility is selected by explicit, clinician-approved, deterministic
patient-context rules. Model attributions are optional context only: a valid
clinical rule still runs when SHAP/Integrated Gradients is unavailable.

Retrieval is restricted to the exact approved excerpt IDs attached to the rule,
with an authorized, approved, current source. E5 + TF-IDF RRF ranks only those
excerpts. No LLM selects tests, diagnoses, treatment, referral or specialty.
"""
from __future__ import annotations

from datetime import datetime, timezone
from functools import lru_cache
from typing import Any
import math

from sqlalchemy import select
from sqlalchemy.orm import Session
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from ..core.config import get_settings
from ..db.models import GuidelineExcerpt, GuidelineSource, RecommendationDefinition
from ..db.rights_models import GuidelineSourceRights
from ..diseases_meta import DISEASES
from .patient_context import ALLOWED_CONTEXT_FIELDS, MEASUREMENT_CONTEXT_CODES
from .provenance import attach_reference_metadata
from .source_rights import can_source_activity, current_deployment_context

_ALLOWED_CATEGORIES = {
    "lab_test_discussion", "clinician_discussion", "referral_discussion",
    "follow_up_discussion", "self_management_discussion",
}
_ALLOWED_OPERATORS = {"eq", "ne", "in", "gte", "gt", "lte", "lt", "present", "missing"}
_ALLOWED_RISK_LEVELS = {"Low", "Moderate", "High", "Very High"}
_MAX_RULE_DEPTH = 8
_MAX_RULE_LEAVES = 40
_MAX_FEATURE_CODES = 104


@lru_cache(maxsize=1)
def _embedding_model():
    settings = get_settings()
    if not settings.RAG_ENABLE_EMBEDDINGS:
        return None
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError:
        return None
    return SentenceTransformer(settings.RAG_EMBEDDING_MODEL)


def _normalise_dt(value: datetime | None) -> datetime | None:
    if value and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _source_is_current(source: GuidelineSource, now: datetime) -> bool:
    start = _normalise_dt(source.effective_from)
    end = _normalise_dt(source.effective_to)
    return not (start and start > now) and not (end and end <= now)


def _is_scalar(value: Any) -> bool:
    if value is None or isinstance(value, (str, bool, int)):
        return True
    if isinstance(value, float):
        return math.isfinite(value)
    return False


def _validate_patient_conditions(node: Any) -> bool:
    """Validate every branch of a bounded, allow-listed boolean condition AST."""
    leaves = [0]

    def walk(part: Any, depth: int) -> bool:
        if depth > _MAX_RULE_DEPTH or not isinstance(part, dict) or not part:
            return False
        if set(part).issubset({"all", "any"}) and len(part) == 1:
            key = next(iter(part))
            children = part[key]
            if not isinstance(children, list) or not children or len(children) > _MAX_RULE_LEAVES:
                return False
            # Validation must inspect every branch, including branches of `any`.
            return all(walk(child, depth + 1) for child in children)
        if set(part) - {"field", "op", "value"} or not {"field", "op"}.issubset(part):
            return False
        field, op = part.get("field"), part.get("op")
        if (not isinstance(field, str) or field not in ALLOWED_CONTEXT_FIELDS
                or not isinstance(op, str) or op not in _ALLOWED_OPERATORS):
            return False
        if op not in {"present", "missing"} and "value" not in part:
            return False
        value = part.get("value")
        if op in {"gte", "gt", "lte", "lt"}:
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
                return False
        elif op == "in":
            if not isinstance(value, list) or not value or len(value) > 25 or any(not _is_scalar(v) for v in value):
                return False
        elif op in {"eq", "ne"} and not _is_scalar(value):
            return False
        leaves[0] += 1
        return leaves[0] <= _MAX_RULE_LEAVES

    valid = walk(node, 0)
    return bool(valid and leaves[0] > 0)


def _evaluate_patient_conditions(node: dict, health_data: dict) -> bool:
    if not _validate_patient_conditions(node):
        return False
    if "all" in node:
        return all(_evaluate_patient_conditions(child, health_data) for child in node["all"])
    if "any" in node:
        return any(_evaluate_patient_conditions(child, health_data) for child in node["any"])

    field, op, expected = node["field"], node["op"], node.get("value")
    actual = health_data.get(field)
    present = actual is not None and actual != ""
    if op == "present":
        return present
    if op == "missing":
        return not present
    if not present:
        return False
    try:
        if op == "eq": return actual == expected
        if op == "ne": return actual != expected
        if op == "in": return isinstance(expected, list) and actual in expected
        if op == "gte": return not isinstance(actual, bool) and float(actual) >= float(expected)
        if op == "gt": return not isinstance(actual, bool) and float(actual) > float(expected)
        if op == "lte": return not isinstance(actual, bool) and float(actual) <= float(expected)
        if op == "lt": return not isinstance(actual, bool) and float(actual) < float(expected)
    except (TypeError, ValueError, OverflowError):
        return False
    return False


def validate_recommendation_rule(rule: Any) -> bool:
    """Validate the persisted recommendation-rule schema; fail closed."""
    allowed = {
        "disease_keys", "risk_levels_any", "patient_conditions",
        "attribution_features_any", "attribution_features_all",
        "attribution_direction", "minimum_abs_attribution",
        "duplicate_measurements",
    }
    if not isinstance(rule, dict) or not rule or set(rule) - allowed:
        return False
    disease_keys = rule.get("disease_keys")
    if (not isinstance(disease_keys, list) or not disease_keys or len(disease_keys) > len(DISEASES)
            or any(not isinstance(key, str) or key not in DISEASES for key in disease_keys)
            or len(set(disease_keys)) != len(disease_keys)):
        return False
    risk_levels = rule.get("risk_levels_any", [])
    if (not isinstance(risk_levels, list)
            or any(not isinstance(level, str) or level not in _ALLOWED_RISK_LEVELS for level in risk_levels)):
        return False
    if not _validate_patient_conditions(rule.get("patient_conditions")):
        return False

    attribution_keys = {
        "attribution_features_any", "attribution_features_all",
        "attribution_direction", "minimum_abs_attribution",
    }
    if set(rule).intersection(attribution_keys):
        any_codes = rule.get("attribution_features_any", [])
        all_codes = rule.get("attribution_features_all", [])
        if (not isinstance(any_codes, list) or not isinstance(all_codes, list)
                or len(any_codes) > _MAX_FEATURE_CODES or len(all_codes) > _MAX_FEATURE_CODES
                or any(not isinstance(code, str) or not code.strip() for code in any_codes + all_codes)
                or (not any_codes and not all_codes)):
            return False
        direction = rule.get("attribution_direction", "positive")
        if not isinstance(direction, str) or direction not in {"positive", "negative", "any"}:
            return False
        threshold = rule.get("minimum_abs_attribution", 0.0)
        if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or not math.isfinite(float(threshold)) or threshold < 0:
            return False

    duplicate_guards = rule.get("duplicate_measurements", [])
    if not isinstance(duplicate_guards, list) or len(duplicate_guards) > 25:
        return False
    seen_measurements = set()
    for guard in duplicate_guards:
        if not isinstance(guard, dict) or set(guard) != {"code", "freshness_days"}:
            return False
        code = guard.get("code")
        freshness_days = guard.get("freshness_days")
        if (
            not isinstance(code, str)
            or code not in MEASUREMENT_CONTEXT_CODES
            or code in seen_measurements
            or isinstance(freshness_days, bool)
            or not isinstance(freshness_days, int)
            or freshness_days < 1
            or freshness_days > 3650
        ):
            return False
        seen_measurements.add(code)
    return True


def _verified_measurement_blocks_duplicate(rule: dict, patient_context: dict) -> bool:
    """Fail closed when a clinician-configured measurement freshness guard applies.

    The freshness period is authored on the rule, never inferred by this
    engine. A verified result with no reliable date (including a future date)
    suppresses the repeat suggestion because its age cannot be established.
    """
    for guard in rule.get("duplicate_measurements", []):
        code = guard["code"]
        freshness_days = guard["freshness_days"]
        has_verified = patient_context.get(f"has_verified_{code}")
        if has_verified is False:
            continue
        if has_verified is not True:
            return True
        has_dated = patient_context.get(f"has_dated_verified_{code}")
        days_since = patient_context.get(f"days_since_latest_verified_{code}")
        if (
            has_dated is not True
            or isinstance(days_since, bool)
            or not isinstance(days_since, int)
            or days_since < 0
        ):
            return True
        if days_since <= freshness_days:
            return True
    return False


def _match_attribution_rule(rule: dict, disease_key: str, risk_level: str, explanation: dict) -> tuple[bool, list[dict]]:
    """Optional attribution filter. With no attribution selectors, it passes."""
    if not validate_recommendation_rule(rule):
        return False, []
    if disease_key not in rule["disease_keys"]:
        return False, []
    levels = rule.get("risk_levels_any", [])
    if levels and risk_level not in levels:
        return False, []

    any_codes = rule.get("attribution_features_any", [])
    all_codes = rule.get("attribution_features_all", [])
    if not any_codes and not all_codes:
        return True, []

    direction = rule.get("attribution_direction", "positive")
    threshold = float(rule.get("minimum_abs_attribution", 0.0))
    rows = explanation.get("attributions", []) if isinstance(explanation, dict) else []
    if not isinstance(rows, list):
        return False, []
    eligible = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        try:
            attribution = float(row.get("attribution", 0.0))
        except (TypeError, ValueError):
            continue
        if not math.isfinite(attribution) or abs(attribution) < threshold:
            continue
        if direction == "positive" and row.get("direction") != "increases":
            continue
        if direction == "negative" and row.get("direction") != "decreases":
            continue
        eligible.append(row)
    eligible_codes = {row.get("feature_code") for row in eligible}
    if any_codes and not eligible_codes.intersection(any_codes):
        return False, []
    if all_codes and not set(all_codes).issubset(eligible_codes):
        return False, []
    selected_codes = set(any_codes) | set(all_codes)
    triggers = [row for row in eligible if row.get("feature_code") in selected_codes]
    return bool(triggers), triggers


def _tfidf_rank(query: str, excerpts: list[tuple[GuidelineExcerpt, GuidelineSource]]) -> tuple[list[int], list[float]]:
    docs = [" ".join((row.section_title or "", row.excerpt_text)) for row, _ in excerpts]
    try:
        vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, max_features=30000)
        matrix = vectorizer.fit_transform(docs + [query])
        scores = cosine_similarity(matrix[-1], matrix[:-1]).ravel()
        order = sorted(range(len(excerpts)), key=lambda index: float(scores[index]), reverse=True)
        return order, [float(score) for score in scores]
    except ValueError:
        return list(range(len(excerpts))), [0.0] * len(excerpts)


def _embedding_rank(query: str, excerpts: list[tuple[GuidelineExcerpt, GuidelineSource]], model_name: str) -> list[int] | None:
    if not excerpts or any(not row.embedding_json or row.embedding_model != model_name for row, _ in excerpts):
        return None
    model = _embedding_model()
    if model is None:
        return None
    try:
        import numpy as np
        query_vector = model.encode(["query: " + query], normalize_embeddings=True, convert_to_numpy=True)[0]
        vectors = np.asarray([row.embedding_json for row, _ in excerpts], dtype=np.float32)
        if vectors.ndim != 2 or vectors.shape[1] != query_vector.shape[0] or not np.isfinite(vectors).all():
            return None
        scores = vectors @ query_vector
        return sorted(range(len(excerpts)), key=lambda index: float(scores[index]), reverse=True)
    except Exception:
        return None


def _hybrid_rank(query: str, excerpts: list[tuple[GuidelineExcerpt, GuidelineSource]], top_k: int = 3) -> tuple[list[dict], str]:
    if not excerpts:
        return [], "none"
    settings = get_settings()
    lexical_order, lexical_scores = _tfidf_rank(query, excerpts)
    embedding_order = _embedding_rank(query, excerpts, settings.RAG_EMBEDDING_MODEL)
    if embedding_order is None:
        if not any(score > 0 for score in lexical_scores):
            return [], "tfidf_no_match"
        ranked = lexical_order[:top_k]
        method = "tfidf_fallback"
    else:
        reciprocal_ranks: dict[int, float] = {}
        for order in (embedding_order, lexical_order):
            for rank, index in enumerate(order, start=1):
                reciprocal_ranks[index] = reciprocal_ranks.get(index, 0.0) + 1.0 / (60 + rank)
        ranked = sorted(reciprocal_ranks, key=reciprocal_ranks.get, reverse=True)[:top_k]
        method = "multilingual_e5_plus_tfidf_rrf"

    results = []
    for rank, index in enumerate(ranked, start=1):
        excerpt, source = excerpts[index]
        results.append({
            "excerpt_id": excerpt.id, "source_id": source.id,
            "source_code": source.source_code, "source_title": source.title,
            "issuing_organization": source.issuing_organization,
            "version": source.version, "jurisdiction": source.jurisdiction,
            "source_url": source.source_url, "section_title": excerpt.section_title,
            "page_reference": excerpt.page_reference, "language": excerpt.language,
            "excerpt": excerpt.excerpt_text, "retrieval_method": method,
            "retrieval_rank": rank,
        })
    return results, method


def generate_evidence_guidance(
    db: Session,
    disease_key: str,
    risk_level: str,
    explanation: dict | None,
    *,
    health_data: dict[str, Any] | None = None,
    language: str = "en",
    country_code: str = "BD",
) -> dict:
    """Return discussion topics matched by clinical rules and approved evidence."""
    if disease_key not in DISEASES:
        return {"status": "unknown_disease", "items": [], "message": "Condition metadata is unavailable."}

    context = health_data or {}
    explanation = explanation if isinstance(explanation, dict) else {}
    definitions = db.scalars(select(RecommendationDefinition).where(
        RecommendationDefinition.approval_status == "approved"
    )).all()
    if not definitions:
        return {
            "status": "no_approved_rules", "items": [], "retrieval_method": "none",
            "message": "No clinician-approved recommendation rules are available. No lab-test or specialist discussion suggestion has been generated.",
        }

    now = datetime.now(timezone.utc)
    allowed_jurisdictions = {str(country_code or "BD").upper(), "GLOBAL", "INTL"}
    items: list[dict] = []
    patient_context_matched = False
    attribution_filter_rejected = False
    any_matching_rule = False
    duplicate_suppressed = False
    methods: set[str] = set()

    for definition in definitions:
        rule = definition.rule_conditions or {}
        if not validate_recommendation_rule(rule):
            continue
        if disease_key not in rule["disease_keys"]:
            continue
        if not _evaluate_patient_conditions(rule["patient_conditions"], context):
            continue
        patient_context_matched = True
        attribution_matches, triggers = _match_attribution_rule(rule, disease_key, risk_level, explanation)
        if not attribution_matches:
            attribution_filter_rejected = True
            continue
        if _verified_measurement_blocks_duplicate(rule, context):
            duplicate_suppressed = True
            continue
        any_matching_rule = True

        excerpt_ids = list(dict.fromkeys(definition.evidence_excerpt_ids or []))
        if not excerpt_ids or not definition.guideline_source_id:
            continue
        rows = db.execute(
            select(GuidelineExcerpt, GuidelineSource)
            .join(GuidelineSource, GuidelineSource.id == GuidelineExcerpt.guideline_source_id)
            .where(
                GuidelineExcerpt.id.in_(excerpt_ids),
                GuidelineExcerpt.guideline_source_id == definition.guideline_source_id,
                GuidelineExcerpt.review_status == "approved",
                GuidelineSource.review_status == "approved",
                GuidelineSource.jurisdiction.in_(sorted(allowed_jurisdictions)),
            )
        ).all()
        source_ids = sorted({source.id for _, source in rows})
        rights_rows = db.scalars(
            select(GuidelineSourceRights).where(
                GuidelineSourceRights.guideline_source_id.in_(source_ids)
            )
        ).all() if source_ids else []
        rights_by_source = {item.guideline_source_id: item for item in rights_rows}
        approved = [
            (excerpt, source) for excerpt, source in rows
            if (
                _source_is_current(source, now)
                and excerpt.excerpt_text.strip()
                and can_source_activity(source, rights_by_source.get(source.id), "internal_retrieval")
                and can_source_activity(source, rights_by_source.get(source.id), "excerpt_display")
            )
        ]
        if not approved:
            continue

        title = definition.title_bn if str(language).lower().startswith("bn") and definition.title_bn else definition.title_en
        explanation_text = definition.explanation_bn if str(language).lower().startswith("bn") and definition.explanation_bn else definition.explanation_en
        # No patient names, IDs, free-text notes or raw measurements enter the retrieval query.
        trigger_codes = " ".join(str(row.get("feature_code", "")) for row in triggers)
        query = f"{DISEASES[disease_key]['name']} {risk_level} {title} {explanation_text} {trigger_codes}"
        evidence, method = _hybrid_rank(query, approved)
        if not evidence:
            continue
        evidence = attach_reference_metadata(db, evidence)
        methods.add(method)
        category = definition.category if definition.category in _ALLOWED_CATEGORIES else "clinician_discussion"
        items.append({
            "code": definition.code,
            "category": category,
            "title": title,
            "explanation": explanation_text,
            "safety_notes": definition.safety_notes,
            "content_version": definition.content_version,
            "triggering_features": [
                {"feature_code": row.get("feature_code"), "feature_name": row.get("feature_name"),
                 "direction": row.get("direction"), "percentage_points": row.get("percentage_points")}
                for row in triggers
            ],
            "evidence": evidence,
            "retrieval_method": method,
            "status": "clinician_approved_evidence_match",
            "not_a_test_order": True,
        })

    if not any_matching_rule:
        if duplicate_suppressed:
            return {
                "status": "suppressed_by_measurement_guard",
                "items": [],
                "retrieval_method": "none",
                "message": (
                    "The clinician-configured duplicate guard found a recent or undated verified measurement, "
                    "or could not establish its age reliably. No repeat discussion suggestion is shown."
                ),
            }
        if patient_context_matched and attribution_filter_rejected:
            message = (
                "Patient-context conditions matched, but an optional attribution filter on the clinician-authored "
                "rule did not match. No discussion topic was generated."
            )
        else:
            message = (
                "No clinician-approved rule passed the available patient-context conditions. "
                "No test or referral suggestion is made."
            )
        return {
            "status": "no_rule_match", "items": [], "retrieval_method": "none",
            "message": message,
        }
    if not items:
        return {
            "status": "missing_approved_evidence", "items": [], "retrieval_method": "none",
            "message": "A clinical rule matched, but its approved, current, rights-cleared evidence was unavailable. No suggestion is shown.",
        }
    return {
        "status": "approved_evidence_available", "items": items,
        "retrieval_method": "+".join(sorted(methods)),
        "message": "These clinician-approved discussion topics matched the recorded patient context and are supported by cited, approved evidence. They are not test orders, diagnoses or treatment instructions.",
    }
