"""Local-only synthetic feature simulator for OneHealthNet.

This module uses the existing Stage 1 dev RAG evaluator as its rule/evidence
adapter. It never calls the ML model, production API, database, or LLM.
Pending/unreviewed source material can be previewed only in this local
development mode and is always returned with its review/rights status.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any

try:
    from app.dev_rag_stage1_evaluator import (
        ALLOWED_CONTEXT_FIELDS,
        DevRagError,
        DevRagIndex,
        evaluate_condition_ast,
        load_rules,
        validate_rule,
    )
except ImportError as exc:  # pragma: no cover - installation error
    raise RuntimeError(
        "Install the OneHealthNet Stage 1 evaluator first: "
        "app/dev_rag_stage1_evaluator.py must be present."
    ) from exc

try:
    from app.dev_rag_stage1_evaluator import _MEASUREMENT_CODES
except ImportError:  # pragma: no cover - defensive compatibility
    _MEASUREMENT_CODES = {
        "fasting_glucose", "hba1c", "creatinine",
        "urine_albumin_creatinine_ratio", "sodium", "potassium",
        "total_cholesterol", "hdl", "triglycerides", "ldl",
        "alt", "ast", "platelet",
    }

BOOLEAN_PREFIXES = (
    "known_", "family_history_", "symptom_",
    "has_verified_", "has_dated_verified_",
)
NUMERIC_FIELDS = {
    "age", "bmi", "weight", "height", "waist_circumference",
    "hip_circumference", "systolic_bp", "diastolic_bp", "pulse_rate",
    "fasting_glucose", "hba1c", "creatinine", "blood_urea_nitrogen",
    "albumin", "total_protein", "calcium", "sodium", "potassium",
    "chloride", "total_bilirubin", "alp", "alt", "ast", "ggt",
    "phosphorus", "uric_acid", "iron", "globulin", "creatine_kinase",
    "lactate_dehydrogenase", "osmolality", "total_cholesterol", "hdl",
    "triglycerides", "ldl", "insulin", "hs_crp",
    "urine_albumin_creatinine_ratio", "wbc", "hemoglobin", "platelet",
    "neutrophil_pct", "lymphocyte_pct",
}
STRING_FIELDS = {"sex", "smoking_status", "alcohol_use", "physical_activity"}

# These are source-described investigation options attached to the five
# existing draft rules. They are discussion candidates, not a bundled order.
# A source may describe alternatives; the clinician chooses the applicable one.
RULE_INVESTIGATION_CANDIDATES: dict[str, list[dict[str, str]]] = {
    "OHN_DM_SCREENING_DGHS_2024": [
        {
            "code": "fasting_plasma_glucose",
            "name": "Fasting plasma glucose (FPG)",
            "kind": "laboratory_test",
            "selection_note": "One of the glucose-testing methods described by the Bangladesh diabetes guideline; not automatically required together with the other options.",
        },
        {
            "code": "hba1c",
            "name": "HbA1c",
            "kind": "laboratory_test",
            "selection_note": "One of the glucose-testing methods described by the Bangladesh diabetes guideline. Consider factors that can affect HbA1c validity.",
        },
        {
            "code": "ogtt_2_sample",
            "name": "Two-sample oral glucose tolerance test (OGTT)",
            "kind": "laboratory_test",
            "selection_note": "A guideline-described alternative pathway; the app does not currently track a verified OGTT result.",
        },
        {
            "code": "random_plasma_glucose",
            "name": "Random plasma glucose (RPG)",
            "kind": "laboratory_test",
            "selection_note": "The cited guideline describes RPG in the setting of symptoms; do not present it as a blanket asymptomatic screening choice.",
        },
    ],
    "OHN_DM_KIDNEY_SCREEN_DGHS_2024": [
        {
            "code": "serum_creatinine_egfr",
            "name": "Serum creatinine with eGFR assessment",
            "kind": "laboratory_test",
            "selection_note": "eGFR is calculated/assessed from kidney-function data; do not treat it as an unrelated second blood draw by default.",
        },
        {
            "code": "urine_acr",
            "name": "Urine albumin-to-creatinine ratio (ACR/UACR)",
            "kind": "laboratory_test",
            "selection_note": "The cited Bangladesh diabetes guideline identifies spot urine ACR as the preferred albuminuria assessment method.",
        },
    ],
    "OHN_CKD_SCREEN_HTN_CVD_KDIGO_2024": [
        {
            "code": "serum_creatinine_egfr",
            "name": "Serum creatinine with eGFR assessment",
            "kind": "laboratory_test",
            "selection_note": "KDIGO describes assessment of GFR; clinicians interpret eGFR in context and confirm chronicity where relevant.",
        },
        {
            "code": "urine_acr",
            "name": "Urine albumin-to-creatinine ratio (ACR/UACR)",
            "kind": "laboratory_test",
            "selection_note": "KDIGO describes urine albumin measurement alongside GFR assessment; one abnormal result alone does not establish CKD.",
        },
    ],
    "OHN_HTN_BASELINE_INVESTIGATIONS_NATIONAL_2023": [
        {
            "code": "serum_sodium",
            "name": "Serum sodium",
            "kind": "laboratory_test",
            "selection_note": "Listed in the Bangladesh hypertension guideline's baseline investigation set.",
        },
        {
            "code": "serum_potassium",
            "name": "Serum potassium",
            "kind": "laboratory_test",
            "selection_note": "Listed in the Bangladesh hypertension guideline's baseline investigation set.",
        },
        {
            "code": "serum_creatinine_egfr",
            "name": "Serum creatinine with eGFR assessment",
            "kind": "laboratory_test",
            "selection_note": "Listed for kidney function assessment; consolidate with kidney-screening indications.",
        },
        {
            "code": "fasting_plasma_glucose",
            "name": "Fasting plasma glucose (FPG)",
            "kind": "laboratory_test",
            "selection_note": "The guideline lists fasting glucose if available; consider the person's diabetes status and prior results.",
        },
        {
            "code": "lipid_profile",
            "name": "Lipid profile",
            "kind": "laboratory_panel",
            "selection_note": "The guideline lists a lipid profile if available; avoid separately duplicating its components.",
        },
        {
            "code": "urine_dipstick",
            "name": "Urine dipstick analysis",
            "kind": "urine_test",
            "selection_note": "A non-blood investigation also listed in the source guideline.",
        },
        {
            "code": "ecg_12_lead",
            "name": "12-lead ECG",
            "kind": "instrumental_investigation",
            "selection_note": "Not a laboratory test; listed separately by the source guideline.",
        },
    ],
    "OHN_DM_ANNUAL_LIPID_PROTOCOL_DRAFT": [
        {
            "code": "lipid_profile",
            "name": "Fasting lipid panel",
            "kind": "laboratory_panel",
            "selection_note": "The underlying primary-care protocol describes a fasting panel. The application's currently represented fields cannot confirm fasting status; the interval and source need clinician reconciliation before rule approval.",
        },
    ],
}


# These application flags indicate whether a clinician-verified result is
# already recorded. A candidate is not considered due merely because a field
# is absent from an incomplete feature payload.
CANDIDATE_COMPLETION_FLAGS: dict[str, tuple[str, ...]] = {
    "fasting_plasma_glucose": ("has_verified_fasting_glucose",),
    "hba1c": ("has_verified_hba1c",),
    "serum_creatinine_egfr": ("has_verified_creatinine",),
    "urine_acr": ("has_verified_urine_albumin_creatinine_ratio",),
    "serum_sodium": ("has_verified_sodium",),
    "serum_potassium": ("has_verified_potassium",),
}

# A full lipid panel cannot be inferred from total cholesterol alone. If any
# component is explicitly missing, it remains a candidate; it is suppressed
# only when all four components are verified in the record.
CANDIDATE_PANEL_COMPLETION_FLAGS: dict[str, tuple[str, ...]] = {
    "lipid_profile": (
        "has_verified_total_cholesterol", "has_verified_hdl",
        "has_verified_triglycerides", "has_verified_ldl",
    ),
}

CANDIDATE_SYMPTOM_REQUIREMENTS: dict[str, tuple[str, ...]] = {
    "random_plasma_glucose": (
        "symptom_polyuria", "symptom_polydipsia", "symptom_unintentional_weight_loss",
    ),
}

CANDIDATE_SELECTION: dict[str, dict[str, str]] = {
    "fasting_plasma_glucose": {
        "selection_group": "glucose_testing_method", "selection_mode": "choose_one_alternative",
    },
    "hba1c": {
        "selection_group": "glucose_testing_method", "selection_mode": "choose_one_alternative",
    },
    "ogtt_2_sample": {
        "selection_group": "glucose_testing_method", "selection_mode": "choose_one_alternative",
    },
    "random_plasma_glucose": {
        "selection_group": "glucose_testing_method", "selection_mode": "choose_one_alternative_when_symptomatic",
    },
    "serum_creatinine_egfr": {
        "selection_group": "kidney_assessment", "selection_mode": "assess_with_urine_albumin",
    },
    "urine_acr": {
        "selection_group": "kidney_assessment", "selection_mode": "assess_with_gfr",
    },
}


def _filter_investigation_candidates(
    rule_code: str,
    candidates: list[dict[str, Any]],
    context: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Separate actionable discussion candidates from unknown/already-recorded items.

    This is deliberately conservative: only explicit verified flags count as
    completed. Missing flags are unknown, not false. Candidates without a
    completion field remain visible but are labeled as requiring a chart check.
    """
    selected: list[dict[str, Any]] = []
    withheld: list[dict[str, Any]] = []
    suppressed: list[dict[str, Any]] = []

    for raw in candidates:
        item = dict(raw)
        code = str(item.get("code") or "")
        item.update(CANDIDATE_SELECTION.get(code, {}))

        symptom_flags = CANDIDATE_SYMPTOM_REQUIREMENTS.get(code, ())
        if symptom_flags:
            symptom_states = [context.get(flag) for flag in symptom_flags]
            if not any(value is True for value in symptom_states):
                if all(value is False for value in symptom_states):
                    item["suppression_reason"] = "required_symptoms_not_present"
                    suppressed.append(item)
                else:
                    item["withheld_reason"] = "symptom_status_incomplete"
                    withheld.append(item)
                continue
            item["indication_status"] = "symptom_condition_present"

        # The Bangladesh diabetes lipid draft includes a 365-day condition.
        # Respect that temporal trigger even when every component exists.
        if rule_code == "OHN_DM_ANNUAL_LIPID_PROTOCOL_DRAFT" and code == "lipid_profile":
            day_fields = (
                "days_since_latest_verified_total_cholesterol",
                "days_since_latest_verified_hdl",
                "days_since_latest_verified_triglycerides",
                "days_since_latest_verified_ldl",
            )
            overdue_fields = [
                field for field in day_fields
                if isinstance(context.get(field), (int, float))
                and not isinstance(context.get(field), bool)
                and context[field] >= 365
            ]
            if overdue_fields:
                item["completion_status"] = "overdue_by_recorded_date"
                item["due_evidence_fields"] = overdue_fields
                selected.append(item)
                continue

        component_flags = CANDIDATE_PANEL_COMPLETION_FLAGS.get(code)
        if component_flags:
            states = [context.get(flag) for flag in component_flags]
            if all(value is True for value in states):
                item["suppression_reason"] = "all_panel_components_verified"
                suppressed.append(item)
                continue
            if rule_code == "OHN_DM_ANNUAL_LIPID_PROTOCOL_DRAFT" and not any(value is False for value in states):
                if any(value is None for value in states):
                    item["completion_status"] = "unknown_requires_record_check"
                    item["completion_tracking_fields"] = list(component_flags)
                    item["selection_note"] = (
                        str(item.get("selection_note") or "")
                        + " Verify the existing record before considering this panel; the system cannot determine whether it is due."
                    ).strip()
                    selected.append(item)
                else:
                    item["withheld_reason"] = "panel_completion_or_dates_not_fully_known"
                    withheld.append(item)
                continue
            item["completion_status"] = "panel_completeness_not_confirmed"
            item["completion_tracking_fields"] = list(component_flags)
            selected.append(item)
            continue

        completion_flags = CANDIDATE_COMPLETION_FLAGS.get(code)
        if completion_flags:
            states = [context.get(flag) for flag in completion_flags]
            if all(value is True for value in states):
                item["suppression_reason"] = "already_verified_in_record"
                suppressed.append(item)
                continue
            if not any(value is False for value in states):
                item["completion_status"] = "unknown_requires_record_check"
                item["completion_tracking_fields"] = list(completion_flags)
                item["selection_note"] = (
                    str(item.get("selection_note") or "")
                    + " Verify the existing record before considering this test; the system cannot determine whether it is due."
                ).strip()
                selected.append(item)
                continue
            item["completion_status"] = "not_verified_in_record"
            item["completion_tracking_fields"] = list(completion_flags)
            selected.append(item)
            continue

        item["completion_status"] = "not_tracked_by_current_app"
        item["selection_note"] = (
            str(item.get("selection_note") or "")
            + " The current feature model cannot verify whether this investigation was already completed; check the clinical record."
        ).strip()
        selected.append(item)

    return selected, withheld, suppressed


def _consolidate_preview_field(previews: list[dict[str, Any]], field: str) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for preview in previews:
        for candidate in preview.get(field, []):
            code = candidate["code"]
            if code not in merged:
                merged[code] = {**candidate, "triggered_by_rules": []}
                order.append(code)
            if preview["code"] not in merged[code]["triggered_by_rules"]:
                merged[code]["triggered_by_rules"].append(preview["code"])
    return [merged[key] for key in order]


class FeatureSimulationError(ValueError):
    """Invalid synthetic feature input or unsafe simulation configuration."""


def _finite_number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise FeatureSimulationError(f"{label} must be a number.")
    if not math.isfinite(float(value)):
        raise FeatureSimulationError(f"{label} must be finite.")
    return float(value)


def _iso_date(value: Any, label: str) -> date:
    if not isinstance(value, str):
        raise FeatureSimulationError(f"{label} must be an ISO date (YYYY-MM-DD).")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise FeatureSimulationError(
            f"{label} must use YYYY-MM-DD format; received {value!r}."
        ) from exc


def _validate_scalar_context(context: dict[str, Any]) -> dict[str, Any]:
    allowed = set(ALLOWED_CONTEXT_FIELDS)
    cleaned: dict[str, Any] = {}
    unknown = sorted(set(context) - allowed)
    if unknown:
        raise FeatureSimulationError(
            "Unknown or non-allow-listed feature field(s): " + ", ".join(unknown)
        )
    for field, value in context.items():
        if value is None:
            continue
        if field.startswith(BOOLEAN_PREFIXES):
            if not isinstance(value, bool):
                raise FeatureSimulationError(f"{field} must be true or false.")
            cleaned[field] = value
        elif field in NUMERIC_FIELDS or field.startswith(
            ("days_since_latest_verified_", "latest_verified_")
        ):
            number = _finite_number(value, field)
            if field.startswith("days_since_latest_verified_") and number < 0:
                raise FeatureSimulationError(f"{field} cannot be negative.")
            cleaned[field] = value
        elif field in STRING_FIELDS:
            if not isinstance(value, str) or len(value) > 100:
                raise FeatureSimulationError(f"{field} must be a short string.")
            cleaned[field] = value
        else:
            # Fail closed for fields added to the app allow-list but not yet
            # explicitly typed in this development simulator.
            raise FeatureSimulationError(
                f"Feature field {field!r} is allow-listed by the app but has no simulator type. "
                "Add an explicit type before using it."
            )
    return cleaned


def _normalise_measurements(
    measurements: Any,
    context: dict[str, Any],
    *,
    complete: bool,
    evaluation_date: date,
) -> dict[str, Any]:
    if measurements is None:
        measurements = {}
    if not isinstance(measurements, dict):
        raise FeatureSimulationError("verified_measurements must be a JSON object.")
    unknown_codes = sorted(set(measurements) - set(_MEASUREMENT_CODES))
    if unknown_codes:
        raise FeatureSimulationError(
            "Unknown measurement code(s): " + ", ".join(unknown_codes)
        )

    allowed_fields = set(ALLOWED_CONTEXT_FIELDS)
    for code in _MEASUREMENT_CODES:
        items = measurements.get(code)
        if items is None:
            if complete:
                flag = f"has_verified_{code}"
                if flag in allowed_fields and flag not in context:
                    context[flag] = False
                dated_flag = f"has_dated_verified_{code}"
                if dated_flag in allowed_fields and dated_flag not in context:
                    context[dated_flag] = False
            continue
        if isinstance(items, dict):
            items = [items]
        if not isinstance(items, list):
            raise FeatureSimulationError(
                f"verified_measurements.{code} must be an object or list of objects."
            )
        verified: list[tuple[date | None, float, str | None]] = []
        for idx, item in enumerate(items):
            label = f"verified_measurements.{code}[{idx}]"
            if not isinstance(item, dict):
                raise FeatureSimulationError(f"{label} must be an object.")
            extra = set(item) - {"value", "unit", "date", "verified"}
            if extra:
                raise FeatureSimulationError(
                    f"{label} has unsupported keys: {', '.join(sorted(extra))}"
                )
            if not isinstance(item.get("verified"), bool):
                raise FeatureSimulationError(f"{label}.verified must be true or false.")
            value = _finite_number(item.get("value"), f"{label}.value")
            unit = item.get("unit")
            if unit is not None and (not isinstance(unit, str) or len(unit) > 40):
                raise FeatureSimulationError(f"{label}.unit must be a short string.")
            recorded = _iso_date(item["date"], f"{label}.date") if item.get("date") else None
            if recorded and recorded > evaluation_date:
                raise FeatureSimulationError(f"{label}.date cannot be in the future.")
            if item["verified"]:
                verified.append((recorded, value, unit))

        has_verified = bool(verified)
        flag = f"has_verified_{code}"
        if flag in allowed_fields:
            if flag in context and context[flag] != has_verified:
                raise FeatureSimulationError(
                    f"{flag} conflicts with verified_measurements.{code}; provide one source of truth."
                )
            context[flag] = has_verified

        dated = [(dt, val, unit) for dt, val, unit in verified if dt is not None]
        dated_flag = f"has_dated_verified_{code}"
        if dated_flag in allowed_fields:
            context[dated_flag] = bool(dated)
        latest_field = f"latest_verified_{code}"
        if verified and latest_field in allowed_fields:
            # Prefer latest dated result; if no dates exist, use last supplied value.
            latest = max(dated, key=lambda x: x[0]) if dated else verified[-1]
            context[latest_field] = latest[1]
        days_field = f"days_since_latest_verified_{code}"
        if dated and days_field in allowed_fields:
            latest_date = max(dated, key=lambda x: x[0])[0]
            context[days_field] = (evaluation_date - latest_date).days
    return context


def load_feature_case(path: str | Path) -> tuple[str, dict[str, Any], date]:
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except FileNotFoundError as exc:
        raise FeatureSimulationError(f"Feature file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise FeatureSimulationError(f"Feature file is invalid JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise FeatureSimulationError("Feature file root must be a JSON object.")
    if payload.get("synthetic_only") is not True:
        raise FeatureSimulationError(
            "This tool accepts synthetic test data only. Set synthetic_only=true."
        )
    allowed_top = {
        "synthetic_only", "case_id", "evaluation_date", "patient_context",
        "verified_measurements", "verified_measurements_complete",
    }
    extra = set(payload) - allowed_top
    if extra:
        raise FeatureSimulationError(
            "Unsupported top-level key(s): " + ", ".join(sorted(extra))
        )
    case_id = payload.get("case_id", Path(path).stem)
    if not isinstance(case_id, str) or not case_id.strip() or len(case_id) > 100:
        raise FeatureSimulationError("case_id must be a non-empty string of at most 100 characters.")
    eval_date = _iso_date(payload["evaluation_date"], "evaluation_date") if payload.get("evaluation_date") else date.today()
    patient_context = payload.get("patient_context")
    if not isinstance(patient_context, dict):
        raise FeatureSimulationError("patient_context must be a JSON object.")
    context = _validate_scalar_context(patient_context)
    complete = payload.get("verified_measurements_complete", False)
    if not isinstance(complete, bool):
        raise FeatureSimulationError("verified_measurements_complete must be true or false.")
    context = _normalise_measurements(
        payload.get("verified_measurements"),
        context,
        complete=complete,
        evaluation_date=eval_date,
    )
    # validate only fields the Stage 1 rule evaluator itself permits
    unknown_after_derivation = sorted(set(context) - set(ALLOWED_CONTEXT_FIELDS))
    if unknown_after_derivation:
        raise FeatureSimulationError(
            "Derived fields are not accepted by the current app allow-list: "
            + ", ".join(unknown_after_derivation)
        )
    return case_id, context, eval_date


def _condition_leaves(node: Any, context: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not isinstance(node, dict):
        return rows
    if "all" in node or "any" in node:
        key = "all" if "all" in node else "any"
        for child in node[key]:
            rows.extend(_condition_leaves(child, context))
        return rows
    field = node.get("field")
    if not isinstance(field, str):
        return rows
    rows.append({
        "field": field,
        "operator": node.get("op"),
        "expected": node.get("value", "<not_applicable>"),
        "actual": context.get(field, "<missing>"),
        "satisfied_individually": evaluate_condition_ast(node, context),
    })
    return rows


def _source_status_for_evidence(index: DevRagIndex, evidence: dict[str, Any]) -> list[dict[str, Any]]:
    statuses: list[dict[str, Any]] = []
    seen: set[tuple[Any, ...]] = set()
    for excerpt_id in evidence.get("excerpt_ids", []):
        for row_index in index.by_excerpt_id.get(excerpt_id, []):
            row = index.records[row_index]
            item = {
                "excerpt_id": excerpt_id,
                "source_id": row.get("source_id"),
                "source_code": row.get("source_code"),
                "source_title": row.get("source_title"),
                "jurisdiction": row.get("jurisdiction") or "UNKNOWN",
                "content_review_status": row.get("review_status") or "not_recorded",
                "source_review_status": row.get("source_review_status") or "not_recorded",
                "rights_review_status": row.get("rights_review_status") or "not_recorded",
                "metadata_status": row.get("metadata_status") or "not_recorded",
                "origin_type": row.get("origin_type") or "not_recorded",
                "page_reference": row.get("page_reference"),
                "source_url": row.get("source_url"),
            }
            signature = tuple(item.values())
            if signature not in seen:
                statuses.append(item)
                seen.add(signature)
    return statuses


def _source_status_summary(status_rows: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "source_record_count": len(status_rows),
        "content_review_states": sorted({str(x["content_review_status"]) for x in status_rows}),
        "source_review_states": sorted({str(x["source_review_status"]) for x in status_rows}),
        "rights_review_states": sorted({str(x["rights_review_status"]) for x in status_rows}),
        "jurisdictions": sorted({str(x["jurisdiction"]) for x in status_rows}),
        "contains_unreviewed_or_unknown_material": any(
            x["content_review_status"] != "approved"
            or x["source_review_status"] not in {"approved", "reviewed"}
            or x["rights_review_status"] not in {"verified_limited", "verified_full", "authorized"}
            or x["jurisdiction"] == "UNKNOWN"
            for x in status_rows
        ),
    }


def _consolidate_candidates(previews: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for preview in previews:
        for candidate in preview["candidate_investigations"]:
            code = candidate["code"]
            if code not in merged:
                merged[code] = {**candidate, "triggered_by_rules": []}
                order.append(code)
            merged[code]["triggered_by_rules"].append(preview["code"])
    return [merged[key] for key in order]



def _evaluate_conditions_with_completion_unknown(
    node: dict[str, Any], context: dict[str, Any]
) -> bool | None:
    """Evaluate rule conditions tri-state, treating only missing verified-test flags as unknown.

    This does not relax demographic, diagnosis, or symptom requirements. It only
    allows a local preview to appear when eligibility is otherwise satisfied
    but test-history fields are unavailable; candidates are labeled for chart
    verification rather than presented as due.
    """
    if not isinstance(node, dict):
        return False
    if "all" in node:
        states = [
            _evaluate_conditions_with_completion_unknown(child, context)
            for child in node["all"]
        ]
        if any(state is False for state in states):
            return False
        return True if all(state is True for state in states) else None
    if "any" in node:
        states = [
            _evaluate_conditions_with_completion_unknown(child, context)
            for child in node["any"]
        ]
        if any(state is True for state in states):
            return True
        return False if all(state is False for state in states) else None

    field = node.get("field")
    op = node.get("op")
    # Missing completion evidence is unknown, not evidence that a test is due.
    if (
        isinstance(field, str)
        and field.startswith("has_verified_")
        and field not in context
        and op in {"eq", "ne", "in", "present"}
    ):
        return None
    return evaluate_condition_ast(node, context)


def load_risk_scores(path: str | Path) -> dict[str, dict[str, Any]]:
    """Load disease probabilities from OneHealthNet's assessment `results` payload.

    Accepted forms:
      {"results": [{"disease": "diabetes", "risk": 0.82, "level": "Very High"}]}
      {"results": [{"disease": "diabetes", "ensemble_probability": 0.82}]}
    """
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except FileNotFoundError as exc:
        raise FeatureSimulationError(f"Risk-score file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise FeatureSimulationError(f"Risk-score file is invalid JSON: {exc}") from exc

    rows = payload.get("results") if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        raise FeatureSimulationError(
            "Risk-score JSON must be a list or an object containing a `results` list."
        )

    scores: dict[str, dict[str, Any]] = {}
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise FeatureSimulationError(f"Risk-score row {index} must be an object.")
        disease = row.get("disease")
        raw_score = row.get("risk", row.get("probability", row.get("ensemble_probability")))
        if not isinstance(disease, str) or not disease.strip():
            raise FeatureSimulationError(f"Risk-score row {index} needs a disease key.")
        if disease in scores:
            raise FeatureSimulationError(f"Duplicate disease risk score: {disease}.")
        score = _finite_number(raw_score, f"risk score for {disease}")
        if not 0.0 <= score <= 1.0:
            raise FeatureSimulationError(f"Risk score for {disease} must be between 0 and 1.")
        level = row.get("level", row.get("risk_level"))
        if level is not None and (not isinstance(level, str) or len(level) > 40):
            raise FeatureSimulationError(f"Risk level for {disease} must be a short string.")
        scores[disease] = {"score": score, "level": level}
    return scores


def _attach_rule_priorities(
    previews: list[dict[str, Any]],
    risk_scores: dict[str, dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """Annotate and stably sort matched rule previews by their highest linked disease score."""
    scores = risk_scores or {}
    for preview in previews:
        ranked = [
            (scores[key]["score"], key, scores[key].get("level"))
            for key in preview.get("disease_keys", [])
            if key in scores
        ]
        if ranked:
            score, disease, level = max(ranked, key=lambda item: item[0])
            preview["priority_score"] = score
            preview["priority_disease"] = disease
            preview["priority_risk_level"] = level
        else:
            preview["priority_score"] = None
            preview["priority_disease"] = None
            preview["priority_risk_level"] = None

    if not scores:
        return previews
    indexed = list(enumerate(previews))
    indexed.sort(
        key=lambda pair: (
            pair[1]["priority_score"] is None,
            -(pair[1]["priority_score"] or 0.0),
            pair[0],
        )
    )
    return [preview for _, preview in indexed]


def _attach_candidate_priorities(
    candidates: list[dict[str, Any]],
    previews: list[dict[str, Any]],
    risk_scores: dict[str, dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """Rank each consolidated investigation using the maximum score of its triggering rules."""
    scores = risk_scores or {}
    preview_by_code = {item["code"]: item for item in previews}
    for candidate in candidates:
        triggers = [
            preview_by_code[code]
            for code in candidate.get("triggered_by_rules", [])
            if code in preview_by_code
        ]
        ranked = [
            (
                float(item["priority_score"]),
                str(item["priority_disease"]),
                item.get("priority_risk_level"),
            )
            for item in triggers
            if item.get("priority_score") is not None
        ]
        ranked.sort(key=lambda item: item[0], reverse=True)
        if ranked:
            candidate["priority_score"] = ranked[0][0]
            candidate["priority_disease"] = ranked[0][1]
            candidate["priority_risk_level"] = ranked[0][2]
            candidate["priority_diseases"] = [
                {"disease": disease, "risk": score, "level": level}
                for score, disease, level in ranked
            ]
        else:
            candidate["priority_score"] = None
            candidate["priority_disease"] = None
            candidate["priority_risk_level"] = None
            candidate["priority_diseases"] = []

    if not scores:
        return candidates
    indexed = list(enumerate(candidates))
    indexed.sort(
        key=lambda pair: (
            pair[1]["priority_score"] is None,
            -(pair[1]["priority_score"] or 0.0),
            pair[0],
        )
    )
    for rank, candidate in enumerate((item for _, item in indexed), start=1):
        candidate["priority_rank"] = rank
    return [candidate for _, candidate in indexed]


def simulate_features(
    index: DevRagIndex,
    rules: list[dict[str, Any]],
    *,
    case_id: str,
    context: dict[str, Any],
    evaluation_date: date,
    disease_filter: str | None = None,
    retrieval: str = "auto",
    top_k: int = 3,
    risk_scores: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if not case_id:
        raise FeatureSimulationError("case_id is required.")
    if not isinstance(context, dict):
        raise FeatureSimulationError("context must be an object.")
    matched: list[str] = []
    previews: list[dict[str, Any]] = []
    invalid_rules: list[dict[str, str]] = []
    missing_ids: dict[str, list[str]] = {}
    ambiguous_ids: dict[str, list[str]] = {}

    for rule in rules:
        valid, reason = validate_rule(rule)
        if not valid:
            invalid_rules.append({"code": str(rule.get("code") or "<unknown>"), "reason": reason})
            continue
        conditions = rule["rule_conditions"]
        disease_keys = conditions["disease_keys"]
        if disease_filter and disease_filter not in disease_keys:
            continue
        match_state = _evaluate_conditions_with_completion_unknown(
            conditions["patient_conditions"], context
        )
        if match_state is False:
            continue
        completion_history_unknown = match_state is None

        code = rule["code"]
        matched.append(code)
        evidence, method, missing, ambiguous = index.retrieve_linked_evidence(
            rule, top_k=top_k, retrieval=retrieval
        )
        if missing:
            missing_ids[code] = missing
        if ambiguous:
            ambiguous_ids[code] = ambiguous
        # Do not return a test discussion without at least one exact linked excerpt.
        if not evidence:
            continue

        source_status_rows = []
        for item in evidence:
            item["source_status_records"] = _source_status_for_evidence(index, item)
            source_status_rows.extend(item["source_status_records"])
        # CIDE-generated research rules may carry their own extracted investigation
        # candidates. Existing manually authored draft rules retain their original
        # mapping as a backwards-compatible fallback.
        raw_candidates = rule.get("candidate_investigations")
        if not isinstance(raw_candidates, list) or not raw_candidates:
            raw_candidates = RULE_INVESTIGATION_CANDIDATES.get(code, [])
        candidate_investigations, withheld_investigations, suppressed_investigations = (
            _filter_investigation_candidates(code, raw_candidates, context)
        )
        previews.append({
            "code": code,
            "disease_keys": disease_keys,
            "category": rule["category"],
            "title_en": rule.get("title_en") or "",
            "title_bn": rule.get("title_bn") or "",
            "explanation_en": rule.get("explanation_en") or "",
            "explanation_bn": rule.get("explanation_bn") or "",
            "safety_notes": rule.get("safety_notes") or "",
            "approval_status": rule.get("approval_status"),
            "content_version": rule.get("content_version"),
            "source_title": rule.get("source_title"),
            "source_code": rule.get("source_code"),
            "guideline_source_id": rule.get("guideline_source_id"),
            "candidate_investigations": candidate_investigations,
            "withheld_investigations": withheld_investigations,
            "suppressed_investigations": suppressed_investigations,
            "condition_trace": _condition_leaves(conditions["patient_conditions"], context),
            "evidence": evidence,
            "source_status_summary": _source_status_summary(source_status_rows),
            "match_status": (
                "eligibility_matched_but_test_history_requires_record_check"
                if completion_history_unknown else "rule_conditions_matched"
            ),
            "retrieval_method": method,
            "status": "development_preview_requires_clinical_review",
            "development_only": True,
            "patient_visible": False,
            "not_a_test_order": True,
        })

    previews = _attach_rule_priorities(previews, risk_scores)
    consolidated_candidates = _consolidate_preview_field(previews, "candidate_investigations")
    consolidated_candidates = _attach_candidate_priorities(
        consolidated_candidates, previews, risk_scores
    )
    withheld_candidates = _consolidate_preview_field(previews, "withheld_investigations")
    suppressed_candidates = _consolidate_preview_field(previews, "suppressed_investigations")

    return {
        "report_type": "onehealthnet_synthetic_feature_simulation",
        "schema_version": 2,
        "case_id": case_id,
        "evaluation_date": evaluation_date.isoformat(),
        "disease_filter": disease_filter,
        "index_document_count": len(index.records),
        "rule_count": len(rules),
        "valid_rule_match_count": len(matched),
        "matched_rule_codes": sorted(set(matched)),
        "preview_rule_codes": sorted({x["code"] for x in previews}),
        "risk_score_priority_enabled": bool(risk_scores),
        "risk_score_priority_note": (
            "Disease risk scores only order eligible, evidence-linked discussion candidates. "
            "They do not create indications, suppress other eligible conditions, or represent a diagnosis."
            if risk_scores else "No disease risk scores supplied; original rule order is retained."
        ),
        "suggestions": previews,
        "consolidated_investigation_candidates": consolidated_candidates,
        "withheld_investigation_candidates": withheld_candidates,
        "suppressed_investigation_candidates": suppressed_candidates,
        "invalid_rules": invalid_rules,
        "missing_linked_excerpt_ids": missing_ids,
        "ambiguous_linked_excerpt_ids": ambiguous_ids,
        "abstained": len(previews) == 0,
        "source_access_mode": "local_development_candidate_access_including_pending_review",
        "development_only": True,
        "synthetic_only": True,
        "patient_visible": False,
        "not_a_test_order": True,
        "limitations": [
            "All matched rules are development drafts; this result is not a diagnosis, medical recommendation, or test order.",
            "Pending/unreviewed source records may be shown only in this local synthetic development workflow; their statuses are not upgraded or approved.",
            "Source similarity ranks evidence only within exact excerpt IDs linked by a rule; it does not discover or authorize new tests.",
            "Unknown or unverified patient features remain missing and do not count as negative findings.",
            "When test-history fields are missing, a candidate may be displayed only as requiring a record check; this does not mean that the test is due. Tests already verified in the record are suppressed where completion tracking exists. Symptom-gated tests remain withheld unless the required symptoms are explicitly present.",
            "Some source-listed investigations are not tracked by the current app and are labeled for chart confirmation rather than assumed due.",
            "No ML prediction, SHAP attribution, LLM call, database write, patient account, or production API is used.",
        ],
    }


def run_simulation(
    *, index_dir: str | Path, rules_path: str | Path, features_path: str | Path,
    retrieval: str, top_k: int, disease_filter: str | None,
    allow_unreviewed: bool,
    risk_scores_path: str | Path | None = None,
) -> dict[str, Any]:
    if not allow_unreviewed:
        raise FeatureSimulationError(
            "This local simulator includes pending/unreviewed source material by design. "
            "Re-run with --allow-unreviewed-development-sources to acknowledge that the output is "
            "research-only and must not be used for patient care."
        )
    case_id, context, eval_date = load_feature_case(features_path)
    index = DevRagIndex.load(index_dir)
    rules = load_rules(rules_path)
    risk_scores = load_risk_scores(risk_scores_path) if risk_scores_path else None
    return simulate_features(
        index, rules, case_id=case_id, context=context,
        evaluation_date=eval_date, disease_filter=disease_filter,
        retrieval=retrieval, top_k=top_k, risk_scores=risk_scores,
    )


def _print(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Local synthetic-only OneHealthNet feature-to-evidence simulator."
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sim = sub.add_parser("simulate", help="Evaluate one synthetic patient feature file.")
    sim.add_argument("--index-dir", required=True)
    sim.add_argument("--rules", default=None, help="Defaults to INDEX_DIR/rules.json.")
    sim.add_argument("--features", required=True)
    sim.add_argument("--retrieval", choices=("auto", "hybrid", "tfidf"), default="auto")
    sim.add_argument("--top-k", type=int, default=3)
    sim.add_argument("--disease-filter", default=None)
    sim.add_argument(
        "--risk-scores", default=None,
        help="Optional OneHealthNet assessment JSON (or results list) with per-disease risk scores; orders matched candidates only.",
    )
    sim.add_argument("--allow-unreviewed-development-sources", action="store_true")
    sim.add_argument("--output", default=None)
    args = parser.parse_args(argv)

    try:
        index_dir = Path(args.index_dir)
        rules_path = Path(args.rules) if args.rules else index_dir / "rules.json"
        result = run_simulation(
            index_dir=index_dir,
            rules_path=rules_path,
            features_path=args.features,
            retrieval=args.retrieval,
            top_k=args.top_k,
            disease_filter=args.disease_filter,
            allow_unreviewed=args.allow_unreviewed_development_sources,
            risk_scores_path=args.risk_scores,
        )
        rendered = json.dumps(result, ensure_ascii=False, indent=2, default=str)
        print(rendered)
        if args.output:
            Path(args.output).expanduser().resolve().write_text(rendered + "\n", encoding="utf-8")
            print(f"\nReport written to: {Path(args.output).expanduser().resolve()}")
        return 0
    except (FeatureSimulationError, DevRagError, OSError, ValueError) as exc:
        print(f"FEATURE SIMULATION ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
