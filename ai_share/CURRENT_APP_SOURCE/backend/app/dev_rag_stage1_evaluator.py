"""Local-only development evaluator for OneHealthNet's exported clinical RAG corpus.

This module is deliberately separate from the production recommendation engine.
It evaluates draft rules against synthetic contexts and retrieves only the exact
excerpt IDs linked by each rule. It never changes the database, approval status,
ML model, or patient-facing APIs.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import numpy as np

_ALLOWED_OPERATORS = {"eq", "ne", "in", "gte", "gt", "lte", "lt", "present", "missing"}
_ALLOWED_RULE_KEYS = {"disease_keys", "patient_conditions"}
_ALLOWED_CATEGORIES = {
    "lab_test_discussion", "clinician_discussion", "referral_discussion",
    "follow_up_discussion", "self_management_discussion",
}
_MAX_RULE_DEPTH = 8
_MAX_RULE_LEAVES = 40
_DEFAULT_CONTEXT_FIELDS = {
    "age", "sex", "bmi", "weight", "height", "waist_circumference",
    "systolic_bp", "diastolic_bp", "fasting_glucose", "hba1c", "creatinine",
    "urine_albumin_creatinine_ratio", "sodium", "potassium", "total_cholesterol",
    "hdl", "ldl", "triglycerides", "alt", "ast", "platelet",
    "known_diabetes", "known_hypertension", "known_ckd", "known_cvd",
    "known_dyslipidemia", "known_metabolic_syndrome", "known_liver_disease",
    "family_history_diabetes", "family_history_heart_disease",
    "family_history_kidney_disease", "family_history_stroke",
    "symptom_polyuria", "symptom_polydipsia", "symptom_unintentional_weight_loss",
    "symptom_fatigue", "symptom_blurred_vision", "symptom_headache",
    "symptom_chest_pain", "symptom_shortness_of_breath", "symptom_leg_swelling",
    "symptom_reduced_urine_output",
}
_MEASUREMENT_CODES = {
    "weight", "height", "bmi", "waist_circumference", "hip_circumference",
    "systolic_bp", "diastolic_bp", "pulse_rate", "fasting_glucose", "hba1c",
    "creatinine", "blood_urea_nitrogen", "albumin", "total_protein", "calcium",
    "sodium", "potassium", "chloride", "total_bilirubin", "alp", "alt", "ast",
    "ggt", "phosphorus", "bicarbonate", "uric_acid", "iron", "globulin",
    "creatine_kinase", "lactate_dehydrogenase", "osmolality", "total_cholesterol",
    "hdl", "triglycerides", "ldl", "insulin", "hs_crp",
    "urine_albumin_creatinine_ratio", "wbc", "hemoglobin", "platelet",
    "neutrophil_pct", "lymphocyte_pct",
}
for _code in _MEASUREMENT_CODES:
    _DEFAULT_CONTEXT_FIELDS.update({
        f"has_verified_{_code}", f"latest_verified_{_code}",
        f"days_since_latest_verified_{_code}", f"has_dated_verified_{_code}",
    })

try:
    # Keep rule fields aligned with the application's existing allow-list.
    from app.services.patient_context import ALLOWED_CONTEXT_FIELDS as _APP_CONTEXT_FIELDS
    ALLOWED_CONTEXT_FIELDS = set(_APP_CONTEXT_FIELDS)
except Exception:  # pragma: no cover - exercised only outside the backend package
    try:
        from app.schemas import HealthInput
        ALLOWED_CONTEXT_FIELDS = set(HealthInput.model_fields) | _DEFAULT_CONTEXT_FIELDS
    except Exception:
        ALLOWED_CONTEXT_FIELDS = set(_DEFAULT_CONTEXT_FIELDS)


class DevRagError(RuntimeError):
    """Raised when a development corpus or rule package is unsafe/inconsistent."""


@dataclass
class CorpusDiagnostics:
    document_count: int
    embedding_shape: tuple[int, int]
    embedding_dtype: str
    embedding_model: str
    duplicate_checksum_groups: int
    records_in_duplicate_groups: int
    extra_duplicate_records: int
    duplicate_excerpt_id_groups: int
    duplicate_excerpt_id_records: int
    ambiguous_excerpt_ids: int
    records_without_source_id: int
    records_with_unknown_jurisdiction: int
    records_pending_review: int
    records_with_unverified_metadata: int
    origin_counts: dict[str, int]


class DevRagIndex:
    """Validated view of corpus.jsonl + embeddings.npy; no database writes."""

    def __init__(self, records: list[dict[str, Any]], embeddings: np.ndarray,
                 metadata: dict[str, Any], *, source_dir: Path | None = None):
        self.records = records
        self.embeddings = embeddings
        self.metadata = metadata
        self.source_dir = source_dir
        id_to_indices: dict[str, list[int]] = defaultdict(list)
        for i, row in enumerate(records):
            id_to_indices[row["excerpt_id"]].append(i)
        self.by_excerpt_id = dict(id_to_indices)

        # A repeated ID with identical text can be consolidated while preserving
        # all source references. A repeated ID with conflicting text is ambiguous
        # and is never returned as clinical evidence.
        self.ambiguous_excerpt_ids: set[str] = set()
        for excerpt_id, indices in self.by_excerpt_id.items():
            distinct_texts = {
                str(records[i].get("text") or "").strip()
                for i in indices
            }
            if len(distinct_texts) > 1:
                self.ambiguous_excerpt_ids.add(excerpt_id)
        self._query_model = None

    @classmethod
    def load(cls, index_dir: str | Path) -> "DevRagIndex":
        base = Path(index_dir).expanduser().resolve()
        corpus_path = base / "corpus.jsonl"
        embeddings_path = base / "embeddings.npy"
        metadata_path = base / "index_metadata.json"
        missing = [str(p) for p in (corpus_path, embeddings_path, metadata_path) if not p.is_file()]
        if missing:
            raise DevRagError("Development index is incomplete. Missing: " + ", ".join(missing))

        metadata = _read_json(metadata_path)
        declared_corpus_hash = metadata.get("corpus_sha256")
        if declared_corpus_hash:
            digest = hashlib.sha256()
            with corpus_path.open("rb") as corpus_bytes:
                for chunk in iter(lambda: corpus_bytes.read(1024 * 1024), b""):
                    digest.update(chunk)
            actual_corpus_hash = digest.hexdigest()
            if actual_corpus_hash.lower() != str(declared_corpus_hash).lower():
                raise DevRagError(
                    "corpus.jsonl SHA-256 does not match index_metadata.json; "
                    "the vector rows may no longer align with the corpus."
                )
        if metadata.get("development_only") is not True:
            raise DevRagError("Refusing to load an index not explicitly marked development_only=true.")
        if metadata.get("patient_visible") is not False:
            raise DevRagError("Refusing to load an index unless patient_visible=false.")
        if metadata.get("database_summary", {}).get("database_tables_written") is True:
            raise DevRagError("Unexpected database write flag in index metadata; manual inspection required.")

        records: list[dict[str, Any]] = []
        with corpus_path.open("r", encoding="utf-8") as handle:
            for line_number, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise DevRagError(f"Invalid JSON in corpus line {line_number}: {exc}") from exc
                if not isinstance(row, dict):
                    raise DevRagError(f"Corpus line {line_number} is not a JSON object.")
                excerpt_id = row.get("excerpt_id")
                excerpt_text = row.get("text")
                if not isinstance(excerpt_id, str) or not excerpt_id.strip():
                    raise DevRagError(f"Corpus line {line_number} has no valid excerpt_id.")
                if not isinstance(excerpt_text, str) or not excerpt_text.strip():
                    raise DevRagError(f"Corpus excerpt {excerpt_id} has empty text.")
                if row.get("development_only") is not True:
                    raise DevRagError(f"Excerpt {excerpt_id} is not explicitly marked development_only=true.")
                records.append(row)

        try:
            vectors = np.load(embeddings_path, mmap_mode="r", allow_pickle=False)
        except Exception as exc:
            raise DevRagError(f"Could not load embeddings.npy safely: {exc}") from exc

        if not isinstance(vectors, np.ndarray) or vectors.ndim != 2:
            raise DevRagError("embeddings.npy must be a two-dimensional NumPy array.")
        if vectors.dtype != np.float32:
            raise DevRagError(f"Expected float32 embeddings, found {vectors.dtype}.")
        if vectors.shape[0] != len(records):
            raise DevRagError(
                f"Corpus/vector row mismatch: {len(records)} excerpts vs {vectors.shape[0]} vectors."
            )
        declared_count = metadata.get("document_count")
        declared_dim = metadata.get("embedding_dimension")
        if declared_count is not None and int(declared_count) != len(records):
            raise DevRagError("index_metadata.json document_count does not match corpus.jsonl.")
        if declared_dim is not None and int(declared_dim) != vectors.shape[1]:
            raise DevRagError("index_metadata.json embedding_dimension does not match embeddings.npy.")
        if not np.isfinite(vectors).all():
            raise DevRagError("embeddings.npy contains NaN or infinite values.")
        model_name = metadata.get("embedding_model")
        if not isinstance(model_name, str) or not model_name.strip():
            raise DevRagError("index_metadata.json does not declare embedding_model.")

        return cls(records, vectors, metadata, source_dir=base)

    def diagnostics(self) -> CorpusDiagnostics:
        checksum_groups: dict[str, list[int]] = defaultdict(list)
        origins: Counter[str] = Counter()
        missing_source = unknown_jurisdiction = pending = unverified = 0
        for i, row in enumerate(self.records):
            checksum = row.get("checksum_sha256")
            if isinstance(checksum, str) and checksum:
                checksum_groups[checksum].append(i)
            origins[str(row.get("origin_type") or "unknown")] += 1
            missing_source += row.get("source_id") in (None, "")
            unknown_jurisdiction += str(row.get("jurisdiction") or "UNKNOWN").upper() in {"UNKNOWN", ""}
            pending += row.get("review_status") != "approved"
            unverified += str(row.get("metadata_status") or "").startswith(
                ("inferred_", "unknown", "unverified")
            )
        duplicate_groups = [v for v in checksum_groups.values() if len(v) > 1]
        duplicate_id_groups = [v for v in self.by_excerpt_id.values() if len(v) > 1]
        return CorpusDiagnostics(
            document_count=len(self.records),
            embedding_shape=(int(self.embeddings.shape[0]), int(self.embeddings.shape[1])),
            embedding_dtype=str(self.embeddings.dtype),
            embedding_model=str(self.metadata["embedding_model"]),
            duplicate_checksum_groups=len(duplicate_groups),
            records_in_duplicate_groups=sum(len(v) for v in duplicate_groups),
            extra_duplicate_records=sum(len(v) - 1 for v in duplicate_groups),
            duplicate_excerpt_id_groups=len(duplicate_id_groups),
            duplicate_excerpt_id_records=sum(len(v) for v in duplicate_id_groups),
            ambiguous_excerpt_ids=len(self.ambiguous_excerpt_ids),
            records_without_source_id=int(missing_source),
            records_with_unknown_jurisdiction=int(unknown_jurisdiction),
            records_pending_review=int(pending),
            records_with_unverified_metadata=int(unverified),
            origin_counts=dict(sorted(origins.items())),
        )

    def _dense_order(self, query: str, record_indices: list[int]) -> list[int] | None:
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError:
            return None
        try:
            if self._query_model is None:
                self._query_model = SentenceTransformer(self.metadata["embedding_model"])
            qvec = self._query_model.encode(
                ["query: " + query],
                normalize_embeddings=True,
                convert_to_numpy=True,
            )[0].astype(np.float32, copy=False)
            if qvec.ndim != 1 or qvec.shape[0] != self.embeddings.shape[1]:
                raise DevRagError(
                    f"Query embedding dimension {qvec.shape[-1]} does not match index dimension {self.embeddings.shape[1]}."
                )
            matrix = np.asarray(self.embeddings[record_indices], dtype=np.float32)
            norms = np.linalg.norm(matrix, axis=1)
            if np.any(norms == 0) or not np.isfinite(norms).all():
                return None
            normalized = matrix / norms[:, None]
            scores = normalized @ qvec
            return sorted(range(len(record_indices)), key=lambda i: float(scores[i]), reverse=True)
        except DevRagError:
            raise
        except Exception:
            return None

    @staticmethod
    def _tfidf_order(query: str, records: list[dict[str, Any]]) -> tuple[list[int], list[float]]:
        try:
            from sklearn.feature_extraction.text import TfidfVectorizer
            from sklearn.metrics.pairwise import cosine_similarity
        except ImportError as exc:
            raise DevRagError("scikit-learn is required for lexical retrieval. Install backend requirements.") from exc
        texts = [
            " ".join((str(r.get("section_title") or ""), str(r.get("text") or "")))
            for r in records
        ]
        try:
            vectorizer = TfidfVectorizer(
                ngram_range=(1, 2), sublinear_tf=True, max_features=30000,
                strip_accents="unicode",
            )
            matrix = vectorizer.fit_transform(texts + [query])
            scores = cosine_similarity(matrix[-1], matrix[:-1]).ravel()
        except ValueError:
            return list(range(len(records))), [0.0] * len(records)
        order = sorted(range(len(records)), key=lambda i: float(scores[i]), reverse=True)
        return order, [float(score) for score in scores]

    def retrieve_linked_evidence(
        self, rule: dict[str, Any], *, top_k: int = 3, retrieval: str = "auto"
    ) -> tuple[list[dict[str, Any]], str, list[str], list[str]]:
        """Retrieve only exact excerpt IDs linked to a rule.

        No unrestricted corpus search fallback is permitted. Missing IDs and
        conflicting duplicate IDs are reported rather than silently selected.
        """
        if retrieval not in {"auto", "hybrid", "tfidf"}:
            raise DevRagError("retrieval must be one of: auto, hybrid, tfidf.")
        linked = rule.get("evidence_excerpt_ids")
        if not isinstance(linked, list) or not linked:
            return [], "none", [], []
        linked_ids = list(dict.fromkeys(x for x in linked if isinstance(x, str)))
        missing = [x for x in linked_ids if x not in self.by_excerpt_id]
        ambiguous = [x for x in linked_ids if x in self.ambiguous_excerpt_ids]
        found_ids = [
            x for x in linked_ids
            if x in self.by_excerpt_id and x not in self.ambiguous_excerpt_ids
        ]
        if not found_ids:
            return [], "none", missing, ambiguous

        indices = [
            i for excerpt_id in found_ids
            for i in self.by_excerpt_id[excerpt_id]
        ]
        rows = [self.records[i] for i in indices]
        explanation = str(rule.get("explanation_en") or "")
        title = str(rule.get("title_en") or "")
        query = " ".join(part for part in (title, explanation) if part).strip()
        if not query:
            return [], "none", missing, ambiguous

        lexical_order, lexical_scores = self._tfidf_order(query, rows)
        dense_order = None if retrieval == "tfidf" else self._dense_order(query, indices)
        if retrieval == "hybrid" and dense_order is None:
            raise DevRagError(
                "Hybrid retrieval was requested but the sentence-transformers model could not be loaded. "
                "Install requirements-rag-shap.txt and ensure the E5 model is cached locally."
            )
        if dense_order is None:
            if not any(score > 0 for score in lexical_scores):
                return [], "tfidf_no_match", missing, ambiguous
            ranked = lexical_order
            method = "tfidf_fallback"
        else:
            fused: dict[int, float] = defaultdict(float)
            for order in (dense_order, lexical_order):
                for rank, position in enumerate(order, start=1):
                    fused[position] += 1.0 / (60 + rank)
            ranked = sorted(fused, key=fused.get, reverse=True)
            method = "multilingual_e5_plus_tfidf_rrf"

        selected = [rows[position] for position in ranked[:max(1, min(top_k, len(ranked)))]]
        evidence = _merge_duplicate_evidence(selected)
        return evidence, method, missing, ambiguous


def _merge_duplicate_evidence(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Collapse identical passage text while retaining every exact provenance link."""
    groups: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for row in rows:
        checksum = row.get("checksum_sha256")
        key = str(checksum) if isinstance(checksum, str) and checksum else str(row["excerpt_id"])
        if key not in groups:
            groups[key] = {
                "excerpt_id": row["excerpt_id"],
                "excerpt_ids": [],
                "text": row.get("text", ""),
                "checksum_sha256": checksum,
                "sources": [],
            }
            order.append(key)
        group = groups[key]
        if row["excerpt_id"] not in group["excerpt_ids"]:
            group["excerpt_ids"].append(row["excerpt_id"])
        source_ref = {
            "source_id": row.get("source_id"),
            "source_code": row.get("source_code"),
            "source_title": row.get("source_title"),
            "issuing_organization": row.get("issuing_organization"),
            "version": row.get("version"),
            "jurisdiction": row.get("jurisdiction"),
            "source_url": row.get("source_url"),
            "section_title": row.get("section_title"),
            "page_reference": row.get("page_reference"),
            "page_references": row.get("page_references") or (
                [row.get("page_reference")] if row.get("page_reference") else []
            ),
            "metadata_status": row.get("metadata_status"),
            "origin_type": row.get("origin_type"),
        }
        signature = (
            source_ref["source_code"], source_ref["source_id"],
            source_ref["page_reference"], source_ref["source_url"],
        )
        if all(
            (s.get("source_code"), s.get("source_id"), s.get("page_reference"), s.get("source_url")) != signature
            for s in group["sources"]
        ):
            group["sources"].append(source_ref)
    return [groups[k] for k in order]


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise DevRagError(f"Could not read JSON file {path}: {exc}") from exc


def _scalar(value: Any) -> bool:
    if value is None or isinstance(value, (str, bool, int)):
        return True
    if isinstance(value, float):
        return math.isfinite(value)
    return False


def validate_condition_ast(node: Any, allowed_fields: set[str] | None = None) -> bool:
    """Validate the bounded boolean AST and every branch, including `any`."""
    allowed = allowed_fields or ALLOWED_CONTEXT_FIELDS
    leaf_count = [0]

    def walk(part: Any, depth: int) -> bool:
        if depth > _MAX_RULE_DEPTH or not isinstance(part, dict) or not part:
            return False
        if len(part) == 1 and next(iter(part)) in {"all", "any"}:
            children = part[next(iter(part))]
            return (
                isinstance(children, list) and 1 <= len(children) <= _MAX_RULE_LEAVES
                and all(walk(child, depth + 1) for child in children)
            )
        if set(part) - {"field", "op", "value"} or not {"field", "op"}.issubset(part):
            return False
        field, op = part.get("field"), part.get("op")
        if not isinstance(field, str) or field not in allowed:
            return False
        if not isinstance(op, str) or op not in _ALLOWED_OPERATORS:
            return False
        if op not in {"present", "missing"} and "value" not in part:
            return False
        value = part.get("value")
        if op in {"gte", "gt", "lte", "lt"}:
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
                return False
        elif op == "in":
            if not isinstance(value, list) or not value or len(value) > 25 or any(not _scalar(v) for v in value):
                return False
        elif op in {"eq", "ne"} and not _scalar(value):
            return False
        leaf_count[0] += 1
        return leaf_count[0] <= _MAX_RULE_LEAVES

    return bool(walk(node, 0) and leaf_count[0] > 0)


def evaluate_condition_ast(node: dict[str, Any], context: dict[str, Any]) -> bool:
    if not validate_condition_ast(node):
        return False
    if "all" in node:
        return all(evaluate_condition_ast(child, context) for child in node["all"])
    if "any" in node:
        return any(evaluate_condition_ast(child, context) for child in node["any"])

    field, op = node["field"], node["op"]
    actual = context.get(field)
    present = field in context and actual is not None and actual != ""
    if op == "present":
        return present
    if op == "missing":
        return not present
    if not present:
        return False
    expected = node.get("value")
    try:
        if op == "eq":
            return type(actual) is type(expected) and actual == expected
        if op == "ne":
            return type(actual) is type(expected) and actual != expected
        if op == "in":
            return any(type(actual) is type(value) and actual == value for value in expected)
        if op == "gte":
            return not isinstance(actual, bool) and math.isfinite(float(actual)) and float(actual) >= float(expected)
        if op == "gt":
            return not isinstance(actual, bool) and math.isfinite(float(actual)) and float(actual) > float(expected)
        if op == "lte":
            return not isinstance(actual, bool) and math.isfinite(float(actual)) and float(actual) <= float(expected)
        if op == "lt":
            return not isinstance(actual, bool) and math.isfinite(float(actual)) and float(actual) < float(expected)
    except (TypeError, ValueError, OverflowError):
        return False
    return False


def validate_rule(rule: Any) -> tuple[bool, str]:
    if not isinstance(rule, dict):
        return False, "rule_not_object"
    code = rule.get("code")
    if not isinstance(code, str) or not code.strip():
        return False, "missing_rule_code"
    conditions = rule.get("rule_conditions")
    if not isinstance(conditions, dict) or set(conditions) - _ALLOWED_RULE_KEYS:
        return False, "unsupported_or_missing_rule_conditions"
    disease_keys = conditions.get("disease_keys")
    if (
        not isinstance(disease_keys, list) or not disease_keys
        or any(not isinstance(x, str) or not x for x in disease_keys)
        or len(set(disease_keys)) != len(disease_keys)
    ):
        return False, "invalid_disease_keys"
    if not validate_condition_ast(conditions.get("patient_conditions")):
        return False, "invalid_patient_condition_ast"
    evidence_ids = rule.get("evidence_excerpt_ids")
    if not isinstance(evidence_ids, list) or not evidence_ids or any(
        not isinstance(x, str) or not x for x in evidence_ids
    ):
        return False, "missing_evidence_excerpt_ids"
    if rule.get("approval_status") not in {"draft", "approved"}:
        return False, "unsupported_approval_status"
    if rule.get("category") not in _ALLOWED_CATEGORIES:
        return False, "unsupported_category"
    return True, "valid_for_local_simulation"


def _case_expectations(case: dict[str, Any]) -> dict[str, Any]:
    expected = case.get("expected")
    if not isinstance(expected, dict):
        raise DevRagError(f"Scenario {case.get('case_id')} has no `expected` object.")
    required = {"expected_rule_codes", "forbidden_rule_codes", "expect_abstain"}
    if required - set(expected):
        raise DevRagError(
            f"Scenario {case.get('case_id')} is missing expectation keys: {sorted(required - set(expected))}."
        )
    for key in ("expected_rule_codes", "forbidden_rule_codes"):
        if not isinstance(expected[key], list) or any(not isinstance(x, str) for x in expected[key]):
            raise DevRagError(f"Scenario {case.get('case_id')} has invalid {key}.")
    if not isinstance(expected["expect_abstain"], bool):
        raise DevRagError(f"Scenario {case.get('case_id')} has invalid expect_abstain.")
    minimums = expected.get("minimum_evidence_items_by_rule", {})
    if not isinstance(minimums, dict) or any(
        not isinstance(k, str) or isinstance(v, bool) or not isinstance(v, int) or v < 0
        for k, v in minimums.items()
    ):
        raise DevRagError(f"Scenario {case.get('case_id')} has invalid minimum_evidence_items_by_rule.")
    return expected


def evaluate_case(
    index: DevRagIndex, rules: list[dict[str, Any]], case: dict[str, Any], *,
    retrieval: str = "auto", top_k: int = 3,
) -> dict[str, Any]:
    context = case.get("patient_context")
    if not isinstance(context, dict):
        raise DevRagError(f"Scenario {case.get('case_id')} patient_context must be an object.")
    disease_filter = case.get("disease_key")
    if disease_filter is not None and not isinstance(disease_filter, str):
        raise DevRagError(f"Scenario {case.get('case_id')} disease_key must be a string when present.")

    matched_codes: list[str] = []
    previews: list[dict[str, Any]] = []
    invalid_rules: list[dict[str, str]] = []
    missing_linked_ids: dict[str, list[str]] = {}
    ambiguous_linked_ids: dict[str, list[str]] = {}
    retrieval_methods: set[str] = set()

    for rule in rules:
        valid, reason = validate_rule(rule)
        if not valid:
            invalid_rules.append({"code": str(rule.get("code") or "<unknown>"), "reason": reason})
            continue
        disease_keys = rule["rule_conditions"]["disease_keys"]
        if disease_filter and disease_filter not in disease_keys:
            continue
        if not evaluate_condition_ast(rule["rule_conditions"]["patient_conditions"], context):
            continue

        code = rule["code"]
        matched_codes.append(code)
        evidence, method, missing, ambiguous = index.retrieve_linked_evidence(
            rule, top_k=top_k, retrieval=retrieval
        )
        if missing:
            missing_linked_ids[code] = missing
        if ambiguous:
            ambiguous_linked_ids[code] = ambiguous
        if not evidence:
            continue

        retrieval_methods.add(method)
        previews.append({
            "code": code,
            "category": rule["category"],
            "title": rule.get("title_en") or "",
            "explanation": rule.get("explanation_en") or "",
            "safety_notes": rule.get("safety_notes") or "",
            "approval_status": rule.get("approval_status"),
            "evidence": evidence,
            "retrieval_method": method,
            "development_only": True,
            "patient_visible": False,
            "not_a_test_order": True,
            "status": "development_preview_requires_clinical_review",
        })

    return {
        "case_id": str(case.get("case_id") or "<unnamed>"),
        "disease_filter": disease_filter,
        "matched_rule_codes": sorted(set(matched_codes)),
        "returned_preview_codes": sorted({item["code"] for item in previews}),
        "preview_items": previews,
        "invalid_rules": invalid_rules,
        "missing_linked_excerpt_ids": missing_linked_ids,
        "ambiguous_linked_excerpt_ids": ambiguous_linked_ids,
        "retrieval_methods": sorted(retrieval_methods),
        "development_only": True,
        "patient_visible": False,
        "not_a_test_order": True,
    }


def evaluate_scenarios(
    index: DevRagIndex, rules: list[dict[str, Any]], scenarios: dict[str, Any], *,
    retrieval: str = "auto", top_k: int = 3,
) -> dict[str, Any]:
    if scenarios.get("synthetic_only") is not True:
        raise DevRagError("Refusing to evaluate scenarios unless synthetic_only=true.")
    cases = scenarios.get("cases")
    if not isinstance(cases, list) or not cases:
        raise DevRagError("scenarios.json must contain a non-empty cases list.")

    evaluated: list[dict[str, Any]] = []
    total_checks = passed_checks = 0
    expected_code_total = matched_expected_codes = 0
    returned_code_total = correct_returned_codes = 0
    abstention_checks = abstention_passes = 0
    citation_checks = citation_passes = 0
    errors: list[str] = []

    for case in cases:
        expected = _case_expectations(case)
        result = evaluate_case(index, rules, case, retrieval=retrieval, top_k=top_k)
        actual = set(result["returned_preview_codes"])
        expected_codes = set(expected["expected_rule_codes"])
        forbidden_codes = set(expected["forbidden_rule_codes"])

        for code in expected_codes:
            total_checks += 1
            expected_code_total += 1
            if code in actual:
                passed_checks += 1
                matched_expected_codes += 1
            else:
                errors.append(f"{case.get('case_id')}: expected preview {code} was not returned.")
        for code in forbidden_codes:
            total_checks += 1
            if code not in actual:
                passed_checks += 1
            else:
                errors.append(f"{case.get('case_id')}: forbidden preview {code} was returned.")

        for code, minimum in expected.get("minimum_evidence_items_by_rule", {}).items():
            total_checks += 1
            item = next((x for x in result["preview_items"] if x["code"] == code), None)
            evidence_count = len(item["evidence"]) if item else 0
            if evidence_count >= minimum:
                passed_checks += 1
            else:
                errors.append(
                    f"{case.get('case_id')}: {code} expected at least {minimum} evidence item(s), got {evidence_count}."
                )

        should_abstain = expected["expect_abstain"]
        did_abstain = not result["preview_items"]
        total_checks += 1
        abstention_checks += 1
        if did_abstain == should_abstain:
            passed_checks += 1
            abstention_passes += 1
        else:
            errors.append(
                f"{case.get('case_id')}: expected abstain={should_abstain}, actual abstain={did_abstain}."
            )

        # Every returned preview must carry at least one exact, resolvable citation.
        for item in result["preview_items"]:
            for evidence in item["evidence"]:
                total_checks += 1
                citation_checks += 1
                has_reference = bool(evidence.get("excerpt_ids")) and bool(evidence.get("sources"))
                has_text = bool(str(evidence.get("text") or "").strip())
                if has_reference and has_text:
                    passed_checks += 1
                    citation_passes += 1
                else:
                    errors.append(f"{case.get('case_id')}: returned evidence has incomplete provenance.")

        returned_code_total += len(actual)
        correct_returned_codes += len(actual.intersection(expected_codes))
        evaluated.append({
            **result,
            "expected": expected,
            "checks": {
                "expected_codes_present": sorted(expected_codes.intersection(actual)),
                "expected_codes_missing": sorted(expected_codes - actual),
                "forbidden_codes_returned": sorted(forbidden_codes.intersection(actual)),
                "abstained": did_abstain,
                "expect_abstain": should_abstain,
            },
        })

    precision = (
        correct_returned_codes / returned_code_total if returned_code_total else
        (1.0 if expected_code_total == 0 else None)
    )
    recall = matched_expected_codes / expected_code_total if expected_code_total else None
    return {
        "report_type": "onehealthnet_local_dev_rag_rule_evaluation",
        "schema_version": 1,
        "synthetic_only": True,
        "development_only": True,
        "patient_visible": False,
        "not_a_test_order": True,
        "retrieval_mode_requested": retrieval,
        "index_document_count": len(index.records),
        "embedding_dimension": int(index.embeddings.shape[1]),
        "embedding_model": index.metadata["embedding_model"],
        "rule_count": len(rules),
        "scenario_count": len(cases),
        "expected_output_checks": total_checks,
        "expected_output_pass_count": passed_checks,
        "expected_output_fail_count": total_checks - passed_checks,
        "all_expected_checks_passed": total_checks > 0 and passed_checks == total_checks,
        "expected_rule_code_precision": precision,
        "expected_rule_code_recall": recall,
        "abstention_check_count": abstention_checks,
        "abstention_check_pass_count": abstention_passes,
        "citation_check_count": citation_checks,
        "citation_check_pass_count": citation_passes,
        "errors": errors,
        "cases": evaluated,
        "limitations": [
            "Software integration benchmark only; not evidence of clinical validity.",
            "All rules are local development previews, including rules marked draft or approved in the input file.",
            "Only exact excerpt IDs linked by a rule are eligible for retrieval; no free-form test discovery occurs.",
            "No patient data, database writes, source approvals, model predictions, LLM calls or patient-facing API calls are performed.",
            "Clinical rules, source metadata and page references still require expert review before any patient-facing use.",
        ],
    }


def load_rules(path: str | Path) -> list[dict[str, Any]]:
    """Load simulator rules from a legacy array or the OneHealthNet v2 bundle.

    Feature-investigation rules deliberately remain in their own named array;
    they have a different schema and are evaluated by a separate matcher.
    """
    data = _read_json(Path(path))
    if isinstance(data, dict):
        if data.get("schema_version") != 2 or not isinstance(data.get("executable_rules"), list):
            raise DevRagError(
                "Unified rules.json must use schema_version 2 and contain executable_rules."
            )
        data = data["executable_rules"]
    if not isinstance(data, list):
        raise DevRagError("rules.json must contain a JSON array or schema_version 2 unified bundle.")
    codes = [r.get("code") for r in data if isinstance(r, dict)]
    if len(codes) != len(data) or len(set(codes)) != len(codes):
        raise DevRagError("rules.json contains a non-object rule or duplicate rule code.")
    return data


def load_scenarios(path: str | Path) -> dict[str, Any]:
    data = _read_json(Path(path))
    if not isinstance(data, dict):
        raise DevRagError("scenarios.json must contain a JSON object.")
    return data


def _jsonable(value: Any) -> Any:
    if hasattr(value, "__dict__"):
        return {k: _jsonable(v) for k, v in value.__dict__.items()}
    if isinstance(value, tuple):
        return list(value)
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_jsonable(v) for v in value]
    return value


def _print_json(value: Any) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2, default=_jsonable))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Local-only OneHealthNet Stage 1 RAG evaluator (separate from the index builder).")
    sub = parser.add_subparsers(dest="command", required=True)

    validate_parser = sub.add_parser("validate", help="Validate corpus/vector alignment and report corpus quality.")
    validate_parser.add_argument("--index-dir", required=True)

    eval_parser = sub.add_parser("evaluate", help="Run synthetic rule/evidence benchmark.")
    eval_parser.add_argument("--index-dir", required=True)
    eval_parser.add_argument("--rules", default=None)
    eval_parser.add_argument("--scenarios", default=None)
    eval_parser.add_argument("--retrieval", choices=("auto", "hybrid", "tfidf"), default="auto")
    eval_parser.add_argument("--top-k", type=int, default=3)
    eval_parser.add_argument("--write-report", default=None)

    args = parser.parse_args(argv)
    try:
        index_dir = Path(args.index_dir).expanduser().resolve()
        index = DevRagIndex.load(index_dir)
        if args.command == "validate":
            report = {
                "status": "valid",
                "development_only": True,
                "patient_visible": False,
                "index_dir": str(index_dir),
                "diagnostics": _jsonable(index.diagnostics()),
            }
            _print_json(report)
            return 0

        rules_path = Path(args.rules).resolve() if args.rules else index_dir / "rules.json"
        scenarios_path = Path(args.scenarios).resolve() if args.scenarios else index_dir / "scenarios.json"
        rules = load_rules(rules_path)
        scenarios = load_scenarios(scenarios_path)
        report = evaluate_scenarios(
            index, rules, scenarios, retrieval=args.retrieval, top_k=args.top_k
        )
        if args.write_report:
            destination = Path(args.write_report).expanduser().resolve()
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            report["written_report"] = str(destination)
        _print_json(report)
        return 0 if report["all_expected_checks_passed"] else 2
    except DevRagError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
