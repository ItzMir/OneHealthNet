"""Feature-aware, local development investigation discussion matcher.

This module deliberately separates assessment-feature matching from the ML
risk model and from the existing approved-rule engine. It returns discussion
topics only; it never creates test orders or clinical eligibility decisions.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

DISEASE_KEYS = (
    "dyslipidemia", "hypertension", "metabolic_syndrome",
    "diabetes", "liver_disease", "cvd", "ckd",
)

FIELD_LABELS = {
    "age": ("Age", "years"),
    "known_hypertension": ("Recorded hypertension", ""),
    "known_cvd": ("Recorded cardiovascular disease", ""),
    "known_ckd": ("Recorded CKD history", ""),
    "known_liver_disease": ("Recorded liver disease", ""),
    "known_diabetes": ("Recorded diabetes", ""),
    "known_dyslipidemia": ("Recorded dyslipidemia", ""),
    "sex": ("Sex", ""),
    "bmi": ("BMI", "kg/m²"),
    "waist_circumference": ("Waist circumference", "cm"),
    "systolic_bp": ("Systolic BP", "mmHg"),
    "diastolic_bp": ("Diastolic BP", "mmHg"),
    "fasting_glucose": ("Fasting glucose", "mg/dL"),
    "hba1c": ("HbA1c", "%"),
    "creatinine": ("Creatinine", "mg/dL"),
    "total_cholesterol": ("Total cholesterol", "mg/dL"),
    "hdl": ("HDL cholesterol", "mg/dL"),
    "triglycerides": ("Triglycerides", "mg/dL"),
    "ldl": ("LDL cholesterol", "mg/dL"),
    "alt": ("ALT", "U/L"),
    "ast": ("AST", "U/L"),
    "platelet": ("Platelet count", "10³/µL"),
    "sodium": ("Sodium", "mmol/L"),
    "potassium": ("Potassium", "mmol/L"),
    "calcium": ("Calcium", "mg/dL"),
    "wbc": ("White blood cell count", "10³/µL"),
    "hemoglobin": ("Hemoglobin", "g/dL"),
    "urine_albumin_creatinine_ratio": ("Urine ACR", "mg/g"),
    "lp_a": ("Lp(a) result", ""),
}

def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)

def _compare(actual: Any, op: str, expected: Any) -> bool | None:
    if actual is None:
        return None
    try:
        if op == "eq":
            if isinstance(actual, bool) or isinstance(expected, bool):
                return type(actual) is type(expected) and actual == expected
            return actual == expected
        if not _number(actual):
            return None
        if op == "gte":
            return actual >= expected
        if op == "gt":
            return actual > expected
        if op == "lte":
            return actual <= expected
        if op == "lt":
            return actual < expected
        if op == "between" and isinstance(expected, list) and len(expected) == 2:
            return expected[0] <= actual <= expected[1]
    except (TypeError, ValueError):
        return None
    return None

def _tri_and(values: list[bool | None]) -> bool | None:
    if any(v is False for v in values):
        return False
    if all(v is True for v in values):
        return True
    return None

def _tri_or(values: list[bool | None]) -> bool | None:
    if any(v is True for v in values):
        return True
    if all(v is False for v in values):
        return False
    return None

def _evaluate(node: Any, context: dict[str, Any]) -> tuple[bool | None, list[dict[str, Any]]]:
    if not isinstance(node, dict):
        return None, [{"status": "invalid_condition"}]

    if "all" in node and isinstance(node["all"], list):
        parts = [_evaluate(child, context) for child in node["all"]]
        return _tri_and([part[0] for part in parts]), [trace for part in parts for trace in part[1]]

    if "any" in node and isinstance(node["any"], list):
        parts = [_evaluate(child, context) for child in node["any"]]
        return _tri_or([part[0] for part in parts]), [trace for part in parts for trace in part[1]]

    if "count_at_least" in node and isinstance(node["count_at_least"], dict):
        spec = node["count_at_least"]
        children = spec.get("conditions")
        minimum = spec.get("minimum")
        if not isinstance(children, list) or not isinstance(minimum, int) or minimum < 1:
            return None, [{"status": "invalid_count_condition"}]
        parts = [_evaluate(child, context) for child in children]
        states = [part[0] for part in parts]
        matched = sum(value is True for value in states)
        unknown = sum(value is None for value in states)
        if matched >= minimum:
            result = True
        elif matched + unknown < minimum:
            result = False
        else:
            result = None
        traces = [trace for part in parts for trace in part[1]]
        traces.append({
            "status": "count_matched" if result is True else (
                "count_not_matched" if result is False else "count_unknown"
            ),
            "matched_components": matched,
            "unknown_components": unknown,
            "required_components": minimum,
        })
        return result, traces

    field = node.get("field")
    op = node.get("op")
    expected = node.get("value")
    if not isinstance(field, str) or not isinstance(op, str):
        return None, [{"status": "invalid_atom"}]
    actual = context.get(field)
    result = _compare(actual, op, expected)
    label, unit = FIELD_LABELS.get(field, (field.replace("_", " ").title(), ""))
    return result, [{
        "field": field,
        "label": label,
        "unit": unit,
        "operator": op,
        "expected": expected,
        "actual": actual,
        "status": "matched" if result is True else (
            "not_matched" if result is False else "unknown"
        ),
    }]

def _format_expected(op: str, expected: Any, unit: str) -> str:
    if op == "between" and isinstance(expected, list):
        return f"{expected[0]}–{expected[1]} {unit}".strip()
    symbols = {"gte": "≥", "gt": ">", "lte": "≤", "lt": "<", "eq": "="}
    if isinstance(expected, bool):
        value = "Yes" if expected else "No"
    else:
        value = str(expected)
    return f"{symbols.get(op, op)} {value} {unit}".strip()

def _input_state(rule: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    fields = rule.get("input_fields") or []
    labels = rule.get("field_labels") or {}
    present = [field for field in fields if context.get(field) is not None]
    missing = [field for field in fields if context.get(field) is None]
    present_values = []
    for field in present:
        label, unit = FIELD_LABELS.get(field, (labels.get(field, field), ""))
        value = context.get(field)
        present_values.append({
            "field": field, "label": label, "value": value, "unit": unit,
        })

    mode = rule.get("mode")
    if mode == "derived_from_inputs" and not missing:
        state = "available_from_existing_data"
    elif fields and not missing:
        state = "already_in_assessment"
    elif fields and present:
        state = "partially_in_assessment"
    elif mode == "one_time_test_history_unknown":
        state = "history_not_captured"
    else:
        state = "not_in_assessment"

    return {
        "input_state": state,
        "present_inputs": present_values,
        "missing_input_labels": [
            labels.get(field, FIELD_LABELS.get(field, (field, ""))[0])
            for field in missing
        ],
    }

def _candidate_evidence(code: str, disease_key: str, catalogue: dict[str, Any]) -> dict[str, Any]:
    item = next(
        (x for x in (catalogue.get("items") or []) if x.get("code") == code),
        None,
    )
    if not item:
        return {"candidate_record_count": 0, "source_references": [], "evidence_quotes": [], "disease_keys_in_cide": []}

    records = item.get("evidence_records") or []
    disease_records = [x for x in records if x.get("disease_key") == disease_key]
    # Do not present another disease area's excerpt as support for this rule.
    selected = disease_records[:2]
    refs = []
    for row in selected:
        for source in row.get("source_references") or []:
            if source not in refs:
                refs.append(source)
    source_rows = []
    for source in refs[:3]:
        source_rows.append({
            "source_title": source.get("source_title") or source.get("source_code") or "Source not named",
            "source_code": source.get("source_code"),
            "page_reference": source.get("page_reference") or source.get("section_title"),
            "source_url": source.get("source_url"),
            "review_status": source.get("review_status"),
            "source_review_status": source.get("source_review_status"),
            "rights_review_status": source.get("rights_review_status"),
            "metadata_status": source.get("metadata_status"),
        })
    quotes = []
    for row in selected:
        quote = row.get("evidence_quote")
        if isinstance(quote, str) and quote.strip() and quote not in quotes:
            quotes.append(quote.strip())
    return {
        "candidate_record_count": item.get("candidate_record_count", 0),
        "source_references": source_rows,
        "evidence_quotes": quotes[:2],
        "disease_keys_in_cide": item.get("disease_keys", []),
    }

def build_feature_investigation_suggestions(
    rules_source: str | Path | dict[str, Any],
    *,
    context: dict[str, Any],
    catalogue: dict[str, Any],
) -> dict[str, Any]:
    """Return feature-triggered topics from a legacy file or unified v2 bundle."""
    if isinstance(rules_source, dict):
        config = rules_source
    else:
        path = Path(rules_source)
        try:
            config = json.loads(path.read_text(encoding="utf-8-sig"))
        except Exception as exc:
            raise ValueError(f"Could not load feature investigation rules ({type(exc).__name__}).") from exc

    if not isinstance(config, dict):
        raise ValueError("Feature investigation rule source has an invalid structure.")
    if config.get("schema_version") == 2:
        rules = config.get("feature_investigation_rules")
    else:
        rules = config.get("rules")
    if not isinstance(rules, list):
        raise ValueError("Feature investigation rules must be a list in the source or unified bundle.")

    grouped: dict[str, list[dict[str, Any]]] = {key: [] for key in DISEASE_KEYS}
    already_available: dict[str, list[dict[str, Any]]] = {key: [] for key in DISEASE_KEYS}
    matched_rule_count = 0

    for rule in rules:
        if not isinstance(rule, dict):
            continue
        disease_key = rule.get("disease_key")
        if disease_key not in grouped:
            continue
        state, trace = _evaluate(rule.get("trigger"), context)
        if state is not True:
            continue

        matched_rule_count += 1
        status = _input_state(rule, context)
        code = rule.get("candidate_code")
        evidence = _candidate_evidence(str(code), disease_key, catalogue)

        explain_fields = rule.get("explain_fields") or []
        trace_by_field = {
            item.get("field"): item for item in trace
            if item.get("status") == "matched" and item.get("field")
        }
        selected_fields = explain_fields or list(trace_by_field)
        matched_features = []
        for field in selected_fields:
            item = trace_by_field.get(field)
            if not item:
                continue
            matched_features.append({
                "label": item.get("label"),
                "field": field,
                "value": item.get("actual"),
                "unit": item.get("unit") or "",
                "condition": _format_expected(item.get("operator", ""), item.get("expected"), item.get("unit") or ""),
            })

        entry = {
            "rule_id": rule.get("id"),
            "disease_key": disease_key,
            "code": code,
            "name": rule.get("display_name") or code,
            "kind": rule.get("kind") or "investigation",
            "reason": rule.get("reason") or "Matched against the saved assessment context.",
            "priority": rule.get("priority", 99),
            "status": status["input_state"],
            "mode": rule.get("mode"),
            "present_inputs": status["present_inputs"],
            "missing_inputs": status["missing_input_labels"],
            "matched_features": matched_features,
            "guideline_title": rule.get("guideline_title"),
            "guideline_url": rule.get("guideline_url"),
            "secondary_guideline_title": rule.get("secondary_guideline_title"),
            "secondary_guideline_url": rule.get("secondary_guideline_url"),
            "candidate_record_count": evidence["candidate_record_count"],
            "source_references": evidence["source_references"],
            "evidence_quotes": evidence["evidence_quotes"],
            "cide_disease_keys": evidence["disease_keys_in_cide"],
            "development_only": True,
            "synthetic_only": True,
            "not_a_test_order": True,
        }

        # Suppress repeat-test suggestions when all corresponding values are
        # already in this assessment. Derived calculations remain visible as
        # "available from existing data", not as a new lab draw.
        if status["input_state"] == "already_in_assessment":
            already_available[disease_key].append(entry)
        else:
            grouped[disease_key].append(entry)

    for key in DISEASE_KEYS:
        grouped[key].sort(key=lambda x: (x["priority"], x["name"].lower()))
        already_available[key].sort(key=lambda x: (x["priority"], x["name"].lower()))

    return {
        "schema_version": 1,
        "matched_rule_count": matched_rule_count,
        "matched_disease_count": sum(bool(grouped[key] or already_available[key]) for key in DISEASE_KEYS),
        "disease_suggestions": grouped,
        "already_in_assessment": already_available,
        "display_note": "Topics are matched from entered assessment values; they are discussion prompts, not test orders.",
        "development_only": True,
        "synthetic_only": True,
        "patient_visible": False,
        "not_a_test_order": True,
    }
