"""Local-only catalogue builder for CIDE post-prediction research candidates.

This module does not generate clinical recommendations or determine test eligibility.
It groups source-linked extraction records, evaluates only the limited condition AST
already attached to each record using tri-state logic, and preserves source review
and rights metadata without upgrading it.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

DISEASE_LABELS = {
    "ckd": "Chronic kidney disease",
    "cvd": "Cardiovascular disease",
    "diabetes": "Diabetes",
    "dyslipidemia": "Dyslipidemia",
    "hypertension": "Hypertension",
    "liver_disease": "Liver disease",
    "metabolic_syndrome": "Metabolic syndrome",
}

SOURCE_FIELDS = (
    "excerpt_id", "source_id", "source_code", "source_title",
    "issuing_organization", "version", "jurisdiction", "source_url",
    "page_reference", "section_title", "review_status",
    "source_review_status", "rights_review_status", "metadata_status",
    "origin_type", "origin_file",
)


class CatalogueError(RuntimeError):
    """Raised when the local CIDE catalogue is missing or malformed."""


def _tri_and(states: list[bool | None]) -> bool | None:
    if any(state is False for state in states):
        return False
    if all(state is True for state in states):
        return True
    return None


def _tri_or(states: list[bool | None]) -> bool | None:
    if any(state is True for state in states):
        return True
    if all(state is False for state in states):
        return False
    return None


def _safe_atom(node: dict[str, Any], context: dict[str, Any]) -> tuple[bool | None, dict[str, Any]]:
    field = node.get("field")
    op = node.get("op")
    expected = node.get("value")
    if not isinstance(field, str) or not field:
        return None, {"field": field, "operator": op, "expected": expected,
                      "actual": None, "status": "invalid_condition"}

    actual = context.get(field)
    if field not in context or actual is None:
        return None, {"field": field, "operator": op, "expected": expected,
                      "actual": None, "status": "unknown"}

    # The current CIDE checkpoint uses only eq and in. Unknown operators abstain.
    if op == "eq":
        # Avoid Python's bool/int equality coercion (True == 1).
        if isinstance(actual, bool) != isinstance(expected, bool):
            result = False
        elif type(actual) is not type(expected) and not (
            isinstance(actual, (int, float)) and not isinstance(actual, bool)
            and isinstance(expected, (int, float)) and not isinstance(expected, bool)
        ):
            result = False
        else:
            result = actual == expected
    elif op == "in" and isinstance(expected, list):
        result = any(
            (type(actual) is type(option) or (
                isinstance(actual, (int, float)) and not isinstance(actual, bool)
                and isinstance(option, (int, float)) and not isinstance(option, bool)
            )) and actual == option
            for option in expected
        )
    else:
        return None, {"field": field, "operator": op, "expected": expected,
                      "actual": actual, "status": "unsupported_operator"}

    return result, {
        "field": field, "operator": op, "expected": expected,
        "actual": actual, "status": "matched" if result else "not_matched",
    }


def evaluate_condition(node: Any, context: dict[str, Any]) -> tuple[bool | None, list[dict[str, Any]]]:
    """Evaluate only the attached simple AST; absent values remain unknown."""
    if not isinstance(node, dict):
        return None, [{"status": "condition_ast_absent_or_invalid"}]
    if "all" in node and isinstance(node["all"], list):
        results = [evaluate_condition(child, context) for child in node["all"]]
        return _tri_and([x[0] for x in results]), [trace for x in results for trace in x[1]]
    if "any" in node and isinstance(node["any"], list):
        results = [evaluate_condition(child, context) for child in node["any"]]
        return _tri_or([x[0] for x in results]), [trace for x in results for trace in x[1]]
    state, trace = _safe_atom(node, context)
    return state, [trace]


def _condition_status(candidate: dict[str, Any], context: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    rule_conditions = candidate.get("rule_conditions")
    if not isinstance(rule_conditions, dict):
        return "not_established_no_condition_ast", []
    node = rule_conditions.get("patient_conditions")
    if not isinstance(node, dict):
        return "not_established_no_condition_ast", []
    state, trace = evaluate_condition(node, context)
    if state is True:
        return "draft_condition_pattern_matches_context_unvalidated", trace
    if state is False:
        return "draft_condition_pattern_does_not_match_recorded_context", trace
    return "context_unknown_or_not_evaluable", trace


def _source_rows(metadata: dict[str, Any]) -> list[dict[str, Any]]:
    refs = []
    primary = metadata.get("source_reference")
    if isinstance(primary, dict):
        refs.append(primary)
    additional = metadata.get("additional_source_references")
    if isinstance(additional, list):
        refs.extend(x for x in additional if isinstance(x, dict))

    seen = set()
    rows = []
    for ref in refs:
        row = {key: ref.get(key) for key in SOURCE_FIELDS}
        signature = tuple(str(row.get(key)) for key in SOURCE_FIELDS)
        if signature in seen:
            continue
        seen.add(signature)
        rows.append(row)
    return rows


def _risk_score(disease_keys: list[str], risk_scores: dict[str, Any]) -> float | None:
    values = []
    for key in disease_keys:
        value = (risk_scores.get(key) or {}).get("score")
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            if 0.0 <= float(value) <= 1.0:
                values.append(float(value))
    return max(values) if values else None


def build_post_prediction_catalogue(
    candidates_path: str | Path,
    *,
    context: dict[str, Any],
    risk_scores: dict[str, Any] | None = None,
    report_path: str | Path | None = None,
) -> dict[str, Any]:
    """Build 1 deduplicated card per canonical investigation, retaining all traces."""
    path = Path(candidates_path)
    if not path.is_file():
        raise CatalogueError(
            f"CIDE candidate file not found: {path}. Copy generated_rule_candidates.json "
            "to DEV_RAG_INDEX_DIR\\cide_checkpoint\\."
        )
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        raise CatalogueError(f"Could not read CIDE candidate JSON ({type(exc).__name__}).") from exc
    if not isinstance(raw, list):
        raise CatalogueError("CIDE candidate file must contain a JSON array.")

    risk_scores = risk_scores or {}
    grouped: dict[str, dict[str, Any]] = {}
    disease_record_counts: Counter[str] = Counter()
    disease_unique_counts: dict[str, set[str]] = {}
    condition_counts: Counter[str] = Counter()
    source_status_counts: dict[str, Counter[str]] = {
        "content_review": Counter(),
        "source_review": Counter(),
        "rights_review": Counter(),
        "metadata": Counter(),
    }
    total_source_refs = 0
    structured_count = 0
    accepted_records = 0

    for candidate in raw:
        if not isinstance(candidate, dict):
            continue
        metadata = candidate.get("discovery_metadata")
        if not isinstance(metadata, dict):
            continue

        # Hard fence: the CIDE output itself must carry its development/synthetic flags.
        if not (
            metadata.get("development_only") is True
            and metadata.get("synthetic_only") is True
            and metadata.get("patient_visible") is False
            and metadata.get("not_a_test_order") is True
        ):
            continue

        investigations = candidate.get("candidate_investigations")
        if not isinstance(investigations, list) or not investigations:
            continue
        investigation = investigations[0]
        if not isinstance(investigation, dict):
            continue

        name = investigation.get("name")
        code = investigation.get("canonical_code") or investigation.get("code")
        kind = investigation.get("kind") or "investigation"
        if not isinstance(name, str) or not name.strip():
            continue
        key = str(code or name.strip().lower())
        disease = metadata.get("disease_key")
        if not isinstance(disease, str) or not disease:
            disease = "unmapped"

        accepted_records += 1
        disease_record_counts[disease] += 1
        disease_unique_counts.setdefault(disease, set()).add(key)

        condition_status, condition_trace = _condition_status(candidate, context)
        condition_counts[condition_status] += 1
        if isinstance(candidate.get("rule_conditions"), dict):
            structured_count += 1

        bucket = grouped.get(key)
        if bucket is None:
            bucket = {
                "code": key,
                "name": name.strip(),
                "alternate_names": [],
                "kind": kind,
                "disease_keys": [],
                "candidate_record_count": 0,
                "structured_condition_record_count": 0,
                "condition_status_counts": {},
                "condition_evaluations": [],
                "evidence_records": [],
                "source_references": [],
                "context_warning_flags": [],
                "candidate_rule_ids": [],
                "risk_priority_score_internal": None,
            }
            grouped[key] = bucket

        bucket["candidate_record_count"] += 1
        if name.strip() != bucket["name"] and name.strip() not in bucket["alternate_names"]:
            bucket["alternate_names"].append(name.strip())
        if disease not in bucket["disease_keys"]:
            bucket["disease_keys"].append(disease)
        if isinstance(candidate.get("rule_conditions"), dict):
            bucket["structured_condition_record_count"] += 1

        counts = bucket["condition_status_counts"]
        counts[condition_status] = counts.get(condition_status, 0) + 1
        bucket["condition_evaluations"].append({
            "disease_key": disease,
            "status": condition_status,
            "condition_trace": condition_trace,
            "rule_id": candidate.get("rule_id"),
        })

        rule_id = candidate.get("rule_id")
        if rule_id and rule_id not in bucket["candidate_rule_ids"]:
            bucket["candidate_rule_ids"].append(rule_id)

        evidence_quote = metadata.get("evidence_quote")
        source_rows = _source_rows(metadata)
        for source in source_rows:
            total_source_refs += 1
            source_state_pairs = (
                ("content_review", source.get("review_status")),
                ("source_review", source.get("source_review_status")),
                ("rights_review", source.get("rights_review_status")),
                ("metadata", source.get("metadata_status")),
            )
            for category, value in source_state_pairs:
                source_status_counts[category][str(value) if value is not None else "not_recorded"] += 1

            signature = tuple(str(source.get(field)) for field in SOURCE_FIELDS)
            if not any(
                tuple(str(existing.get(field)) for field in SOURCE_FIELDS) == signature
                for existing in bucket["source_references"]
            ):
                bucket["source_references"].append(source)

        evidence_item = {
            "rule_id": rule_id,
            "disease_key": disease,
            "investigation_alias": metadata.get("matched_investigation_alias"),
            "evidence_quote": evidence_quote,
            "broader_source_context": metadata.get("broader_source_context"),
            "source_statement_sha256": metadata.get("source_statement_sha256"),
            "source_reference_count": len(source_rows),
            "source_references": source_rows,
            "context_warning_flags": list(metadata.get("context_warning_flags") or []),
            "disease_terms_seen": list(metadata.get("disease_terms_seen") or []),
            "action_cue_detected": metadata.get("action_cue_detected") is True,
            "generation_method": metadata.get("generation_method"),
            "condition_parse_status": metadata.get("condition_parse_status"),
            "condition_status": condition_status,
            "condition_trace": condition_trace,
        }
        evidence_signature = (
            str(rule_id), str(evidence_quote), str(disease),
            str(metadata.get("source_statement_sha256")),
        )
        if not any(
            (
                str(existing.get("rule_id")),
                str(existing.get("evidence_quote")),
                str(existing.get("disease_key")),
                str(existing.get("source_statement_sha256")),
            ) == evidence_signature
            for existing in bucket["evidence_records"]
        ):
            bucket["evidence_records"].append(evidence_item)

        for flag in metadata.get("context_warning_flags") or []:
            if flag not in bucket["context_warning_flags"]:
                bucket["context_warning_flags"].append(flag)

    if not accepted_records:
        raise CatalogueError(
            "No valid synthetic/development CIDE candidate records were found; "
            "the catalogue was not created."
        )

    for bucket in grouped.values():
        bucket["disease_keys"].sort()
        bucket["alternate_names"].sort()
        bucket["context_warning_flags"].sort()
        bucket["source_references"].sort(
            key=lambda x: (str(x.get("source_title") or ""), str(x.get("page_reference") or ""))
        )
        bucket["evidence_records"].sort(
            key=lambda x: (
                x.get("condition_status") != "draft_condition_pattern_matches_context_unvalidated",
                x.get("condition_status") != "context_unknown_or_not_evaluable",
                x.get("disease_key") or "",
                x.get("rule_id") or "",
            )
        )
        bucket["disease_labels"] = [
            DISEASE_LABELS.get(key, key.replace("_", " ").title())
            for key in bucket["disease_keys"]
        ]
        bucket["disease_context_statuses"] = {}
        for disease_key in bucket["disease_keys"]:
            disease_rows = [
                row for row in bucket["condition_evaluations"]
                if row["disease_key"] == disease_key
            ]
            disease_counts = Counter(row["status"] for row in disease_rows)
            if disease_counts.get("draft_condition_pattern_matches_context_unvalidated", 0):
                disease_status = "some_draft_condition_patterns_match_unvalidated"
            elif disease_counts.get("context_unknown_or_not_evaluable", 0):
                disease_status = "context_unknown_or_not_evaluable"
            elif disease_counts.get("draft_condition_pattern_does_not_match_recorded_context", 0):
                disease_status = "draft_patterns_do_not_match_recorded_context"
            else:
                disease_status = "applicability_not_established_no_condition_ast"
            bucket["disease_context_statuses"][disease_key] = disease_status

        bucket["risk_priority_score_internal"] = _risk_score(bucket["disease_keys"], risk_scores)
        # No clinical "eligible" / "recommended" flag is ever produced.
        statuses = Counter(x["status"] for x in bucket["condition_evaluations"])
        if statuses.get("draft_condition_pattern_matches_context_unvalidated", 0):
            bucket["overall_context_status"] = "some_draft_condition_patterns_match_unvalidated"
        elif statuses.get("context_unknown_or_not_evaluable", 0):
            bucket["overall_context_status"] = "context_unknown_or_not_evaluable"
        elif statuses.get("draft_condition_pattern_does_not_match_recorded_context", 0):
            bucket["overall_context_status"] = "draft_patterns_do_not_match_recorded_context"
        else:
            bucket["overall_context_status"] = "applicability_not_established_no_condition_ast"

    items = list(grouped.values())
    risk_ordering_enabled = bool(risk_scores)
    if risk_ordering_enabled:
        items.sort(key=lambda x: (
            x["risk_priority_score_internal"] is None,
            -(x["risk_priority_score_internal"] or 0.0),
            -x["candidate_record_count"],
            x["name"].lower(),
        ))
    else:
        items.sort(key=lambda x: (-x["candidate_record_count"], x["name"].lower()))

    for rank, item in enumerate(items, start=1):
        item["display_order"] = rank
        item.pop("risk_priority_score_internal", None)

    report = {}
    if report_path:
        p = Path(report_path)
        if p.is_file():
            try:
                loaded = json.loads(p.read_text(encoding="utf-8-sig"))
                if isinstance(loaded, dict):
                    report = loaded
            except Exception:
                report = {}

    return {
        "report_type": "onehealthnet_cide_post_prediction_investigation_catalogue",
        "schema_version": 1,
        "catalogue_status": "local_development_research_candidates",
        "generated_at_utc": report.get("generated_at_utc"),
        "candidate_discovery_record_count": accepted_records,
        "unique_investigation_count": len(items),
        "structured_condition_record_count": structured_count,
        "unresolved_or_no_ast_record_count": accepted_records - structured_count,
        "disease_coverage": {
            key: {
                "label": DISEASE_LABELS.get(key, key.replace("_", " ").title()),
                "candidate_record_count": disease_record_counts[key],
                "unique_investigation_count": len(disease_unique_counts.get(key, set())),
            }
            for key in sorted(disease_record_counts)
        },
        "condition_status_counts": dict(condition_counts),
        "source_reference_count": total_source_refs,
        "source_status_counts": {
            category: dict(counts) for category, counts in source_status_counts.items()
        },
        "risk_score_priority_enabled": risk_ordering_enabled,
        "risk_score_priority_note": (
            "Stored disease risk scores only reorder the displayed research topics. "
            "They do not create clinical indications, establish eligibility, remove topics, or imply diagnosis."
            if risk_ordering_enabled else
            "No stored risk scores were available; catalogue order uses extraction frequency only."
        ),
        "source_review_note": (
            "Review and rights statuses are passed through as recorded. Pending, unreviewed, "
            "no-rights-record, and unverified metadata are not treated as approved."
        ),
        "development_only": True,
        "synthetic_only": True,
        "patient_visible": False,
        "not_a_test_order": True,
        "not_a_clinical_recommendation": True,
        "items": items,
        "limitations": [
            "This is an automated source-discovery catalogue, not a clinically validated investigation list.",
            "The extraction's action cue and disease/test co-mention do not establish a patient-specific indication.",
            "No-condition-AST records remain applicability-not-established; they are not silently treated as matched or mismatched.",
            "AST matches are heuristic context overlaps only and are not clinical eligibility decisions.",
            "All source review and rights states remain exactly as recorded; no approval or rights status is upgraded.",
            "Disease risk scores only reorder topics; they do not determine whether an investigation is appropriate.",
            "The catalogue is for local synthetic development review only and must not be used to order tests or advise patients.",
        ],
    }
