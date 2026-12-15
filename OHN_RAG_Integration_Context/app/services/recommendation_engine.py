"""Evidence-gated clinical recommendation engine.

A model attribution is contextual evidence only. It cannot independently
select a laboratory test, referral or specialist. A patient-facing discussion
topic requires ALL of the following:
  1) a clinician-approved recommendation definition;
  2) a passing patient eligibility/context rule;
  3) a passing signed-attribution rule;
  4) an approved, current source with explicitly authorized reuse;
  5) approved excerpts linked to that exact definition.

Retrieval is hybrid multilingual-E5 + TF-IDF reciprocal-rank fusion when an
embedding index exists. If optional embeddings are not installed/available,
TF-IDF is used and the retrieval method is reported. No generative model can
invent tests, diagnoses, treatment or referrals in this service.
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

from ..db.models import GuidelineExcerpt, GuidelineSource, RecommendationDefinition
from .provenance import attach_reference_metadata
from ..diseases_meta import DISEASES
from ..schemas import HealthInput
from ..core.config import get_settings

_ALLOWED_CATEGORIES = {
    "lab_test_discussion", "clinician_discussion", "referral_discussion",
    "follow_up_discussion", "self_management_discussion",
}
_ALLOWED_OPERATORS = {"eq", "ne", "in", "gte", "gt", "lte", "lt", "present", "missing"}
_ALLOWED_HEALTH_FIELDS = set(HealthInput.model_fields)
_MAX_RULE_DEPTH = 8
_MAX_RULE_LEAVES = 40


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


def _normalise_dt(value):
    if value and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _source_is_current(source: GuidelineSource, now: datetime) -> bool:
    start = _normalise_dt(source.effective_from)
    end = _normalise_dt(source.effective_to)
    return not (start and start > now) and not (end and end <= now)


def _validate_patient_conditions(node: Any) -> bool:
    """Strict allow-listed boolean AST; unknown fields/operators fail closed."""
    leaves = [0]

    def walk(part: Any, depth: int) -> bool:
        if depth > _MAX_RULE_DEPTH or not isinstance(part, dict) or not part:
            return False
        if set(part).issubset({"all", "any"}) and set(part):
            if len(part) != 1:
                return False
            key = next(iter(part))
            children = part[key]
            if not isinstance(children, list) or not children or len(children) > _MAX_RULE_LEAVES:
                return False
            checks = [walk(child, depth + 1) for child in children]
            return all(checks) if key == "all" else any(checks)
        if set(part) - {"field", "op", "value"} or not {"field", "op"}.issubset(part):
            return False
        field, op = part.get("field"), part.get("op")
        if field not in _ALLOWED_HEALTH_FIELDS or op not in _ALLOWED_OPERATORS:
            return False
        if op not in {"present", "missing"} and "value" not in part:
            return False
        if op in {"gte", "gt", "lte", "lt"}:
            value = part.get("value")
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
                return False
        if op == "in":
            values = part.get("value")
            if not isinstance(values, list) or not values or len(values) > 25:
                return False
            if any(isinstance(value, (dict, list)) for value in values):
                return False
        if op in {"eq", "ne"} and isinstance(part.get("value"), (dict, list)):
            return False
        leaves[0] += 1
        return leaves[0] <= _MAX_RULE_LEAVES

    return walk(node, 0) and leaves[0] > 0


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
        if op == "gte": return float(actual) >= float(expected)
        if op == "gt": return float(actual) > float(expected)
        if op == "lte": return float(actual) <= float(expected)
        if op == "lt": return float(actual) < float(expected)
    except (TypeError, ValueError, OverflowError):
        return False
    return False


def _match_attribution_rule(rule: dict, disease_key: str, risk_level: str, explanation: dict) -> tuple[bool, list[dict]]:
    allowed = {
        "disease_keys", "risk_levels_any", "attribution_features_any", "attribution_features_all",
        "attribution_direction", "minimum_abs_attribution", "patient_conditions",
    }
    if not isinstance(rule, dict) or not rule or set(rule) - allowed:
        return False, []
    disease_keys = rule.get("disease_keys", [])
    if not isinstance(disease_keys, list) or disease_key not in disease_keys:
        return False, []
    levels = rule.get("risk_levels_any", [])
    if not isinstance(levels, list) or (levels and risk_level not in levels):
        return False, []
    direction = rule.get("attribution_direction", "positive")
    if direction not in {"positive", "negative", "any"}:
        return False, []
    try:
        threshold = float(rule.get("minimum_abs_attribution", 0.0))
    except (TypeError, ValueError):
        return False, []
    if not math.isfinite(threshold) or threshold < 0:
        return False, []
    any_codes, all_codes = rule.get("attribution_features_any", []), rule.get("attribution_features_all", [])
    if not isinstance(any_codes, list) or not isinstance(all_codes, list) or (not any_codes and not all_codes):
        return False, []
    rows = explanation.get("attributions", [])
    if not isinstance(rows, list):
        return False, []
    eligible = []
    for row in rows:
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
    matched_codes = set(any_codes) | set(all_codes)
    triggers = [row for row in eligible if row.get("feature_code") in matched_codes]
    return bool(triggers), triggers


def _tfidf_rank(query: str, excerpts: list[tuple[GuidelineExcerpt, GuidelineSource]]) -> list[int]:
    docs = [" ".join((row.section_title or "", row.excerpt_text)) for row, _ in excerpts]
    try:
        vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, max_features=30000)
        matrix = vectorizer.fit_transform(docs + [query])
        scores = cosine_similarity(matrix[-1], matrix[:-1]).ravel()
        return sorted(range(len(excerpts)), key=lambda i: float(scores[i]), reverse=True), scores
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
        q = model.encode(["query: " + query], normalize_embeddings=True)[0]
        vectors = np.asarray([row.embedding_json for row, _ in excerpts], dtype=np.float32)
        scores = vectors @ q
        return sorted(range(len(excerpts)), key=lambda i: float(scores[i]), reverse=True)
    except Exception:
        return None


def _hybrid_rank(query: str, excerpts: list[tuple[GuidelineExcerpt, GuidelineSource]], top_k: int = 3) -> tuple[list[dict], str]:
    if not excerpts:
        return [], "none"
    settings = get_settings()
    lexical_order, lexical_scores = _tfidf_rank(query, excerpts)
    embedding_order = _embedding_rank(query, excerpts, settings.RAG_EMBEDDING_MODEL)
    if embedding_order is None:
        if not any(float(score) > 0 for score in lexical_scores):
            return [], "tfidf_no_match"
        ranked_indexes = lexical_order[:top_k]
        method = "tfidf_fallback"
    else:
        # Reciprocal Rank Fusion avoids combining incompatible score scales.
        rrf = {}
        for order in (embedding_order, lexical_order):
            for rank, idx in enumerate(order, start=1):
                rrf[idx] = rrf.get(idx, 0.0) + 1.0 / (60 + rank)
        ranked_indexes = sorted(rrf, key=rrf.get, reverse=True)[:top_k]
        method = "multilingual_e5_plus_tfidf_rrf"

    results = []
    for idx in ranked_indexes:
        excerpt, source = excerpts[idx]
        results.append({
            "excerpt_id": excerpt.id, "source_id": source.id, "source_code": source.source_code,
            "source_title": source.title, "issuing_organization": source.issuing_organization,
            "version": source.version, "jurisdiction": source.jurisdiction,
            "source_url": source.source_url, "section_title": excerpt.section_title,
            "page_reference": excerpt.page_reference, "language": excerpt.language,
            "excerpt": excerpt.excerpt_text, "retrieval_method": method,
        })
    return results, method


def generate_evidence_guidance(
    db: Session,
    disease_key: str,
    risk_level: str,
    explanation: dict,
    *,
    health_data: dict[str, Any] | None = None,
    language: str = "en",
) -> dict:
    """Return approved rule matches with approved, rights-cleared evidence."""
    if disease_key not in DISEASES:
        return {"status": "unknown_disease", "items": [], "message": "Condition metadata is unavailable."}
    health_data = health_data or {}
    definitions = db.scalars(select(RecommendationDefinition).where(
        RecommendationDefinition.approval_status == "approved"
    )).all()
    if not definitions:
        return {"status": "no_approved_rules", "items": [], "retrieval_method": "none",
                "message": "No clinician-approved recommendation rules are available. No test or specialist suggestions have been generated."}

    now = datetime.now(timezone.utc)
    items, any_matching_rule, methods = [], False, set()
    for definition in definitions:
        rule = definition.rule_conditions or {}
        patient_conditions = rule.get("patient_conditions") if isinstance(rule, dict) else None
        if not _validate_patient_conditions(patient_conditions):
            continue
        if not _evaluate_patient_conditions(patient_conditions, health_data):
            continue
        matches, triggers = _match_attribution_rule(rule, disease_key, risk_level, explanation)
        if not matches:
            continue
        any_matching_rule = True
        excerpt_ids = definition.evidence_excerpt_ids or []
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
                GuidelineSource.reuse_permission_status == "authorized",
                GuidelineSource.jurisdiction.in_(["BD", "GLOBAL", "INTL"]),
            )
        ).all()
        approved = [(excerpt, source) for excerpt, source in rows
                    if _source_is_current(source, now) and excerpt.excerpt_text.strip()]
        if not approved:
            continue

        title = definition.title_bn if language.startswith("bn") and definition.title_bn else definition.title_en
        explanation_text = definition.explanation_bn if language.startswith("bn") and definition.explanation_bn else definition.explanation_en
        trigger_text = " ".join(
            f"{r.get('feature_name', r.get('feature_code', ''))} {r.get('feature_code', '')} value {r.get('input_value', '')} {r.get('direction', '')}"
            for r in triggers
        )
        query = f"{DISEASES[disease_key]['name']} {risk_level} {title} {explanation_text} {trigger_text}"
        evidence, method = _hybrid_rank(query, approved)
        if not evidence:
            continue
        # Attach every article/section occurrence, not just the first page
        # reference retained on the canonical excerpt row.
        evidence = attach_reference_metadata(db, evidence)
        methods.add(method)
        category = definition.category if definition.category in _ALLOWED_CATEGORIES else "clinician_discussion"
        items.append({
            "code": definition.code, "category": category, "title": title,
            "explanation": explanation_text, "safety_notes": definition.safety_notes,
            "content_version": definition.content_version,
            "triggering_features": [
                {"feature_code": r.get("feature_code"), "feature_name": r.get("feature_name"),
                 "direction": r.get("direction"), "percentage_points": r.get("percentage_points")}
                for r in triggers
            ],
            "evidence": evidence, "retrieval_method": method,
            "status": "clinician_approved_evidence_match",
        })
    if not any_matching_rule:
        return {"status": "no_rule_match", "items": [], "retrieval_method": "none",
                "message": "No approved rule passed both patient eligibility and model-attribution conditions. No test or referral suggestion is made."}
    if not items:
        return {"status": "missing_approved_evidence", "items": [], "retrieval_method": "none",
                "message": "A rule matched, but its rights-cleared, approved and current source excerpts are unavailable. No suggestion is shown."}
    return {"status": "approved_evidence_available", "items": items,
            "retrieval_method": "+".join(sorted(methods)),
            "message": "These are clinician-approved discussion topics matched to patient context and model-attribution signals, supported by cited guideline excerpts. They are not test orders or a diagnosis."}
