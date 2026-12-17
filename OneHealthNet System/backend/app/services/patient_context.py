"""Build a privacy-minimised, deterministic context for approved clinical rules.

Only allow-listed structured fields are exposed to the rule engine. Free-text
notes, names, addresses, medications and other identifying information are
never copied into the RAG query or rule context.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import PatientMeasurement
from ..schemas import HealthInput

MEASUREMENT_CONTEXT_CODES = {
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

CONDITION_ALIASES = {
    "diabetes": {"diabetes", "type 2 diabetes", "type 2 diabetes mellitus", "t2dm"},
    "hypertension": {"hypertension", "high blood pressure"},
    "ckd": {"ckd", "chronic kidney disease"},
    "dyslipidemia": {"dyslipidemia", "high cholesterol", "hyperlipidemia"},
    "cvd": {"cvd", "cardiovascular disease", "heart disease", "stroke"},
    "metabolic_syndrome": {"metabolic syndrome"},
    "liver_disease": {"liver disease", "fatty liver disease", "nafld", "masld"},
}

SUPPORTED_SYMPTOMS = {
    "polyuria", "polydipsia", "unintentional_weight_loss", "fatigue",
    "blurred_vision", "headache", "chest_pain", "shortness_of_breath",
    "leg_swelling", "reduced_urine_output",
}
SUPPORTED_FAMILY_HISTORY = {"diabetes", "heart_disease", "kidney_disease", "stroke"}

# Medication details (names, doses and notes) are deliberately excluded from
# rule context. Only these aggregate, non-identifying status fields are exposed.
MEDICATION_CONTEXT_FIELDS = {
    "medication_history_status",
    "has_current_medications", "current_medication_count",
    "has_discontinued_medications", "discontinued_medication_count",
    "has_historical_medications", "historical_medication_count",
}

ALLOWED_CONTEXT_FIELDS = set(HealthInput.model_fields) | MEDICATION_CONTEXT_FIELDS
ALLOWED_CONTEXT_FIELDS.update(f"family_history_{key}" for key in SUPPORTED_FAMILY_HISTORY)
for _condition in CONDITION_ALIASES:
    ALLOWED_CONTEXT_FIELDS.add(f"known_{_condition}")
for _symptom in SUPPORTED_SYMPTOMS:
    ALLOWED_CONTEXT_FIELDS.add(f"symptom_{_symptom}")
for _code in MEASUREMENT_CONTEXT_CODES:
    ALLOWED_CONTEXT_FIELDS.update({
        f"has_verified_{_code}",
        f"latest_verified_{_code}",
        f"days_since_latest_verified_{_code}",
        f"has_dated_verified_{_code}",
    })


def _normalise_token(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    value = value.strip().lower()
    return re.sub(r"\s+", " ", value)


def _extract_condition_flags(section: Any) -> dict[str, bool | None]:
    """Read only explicit structured diagnoses; never infer from free text."""
    result: dict[str, bool | None] = {f"known_{key}": None for key in CONDITION_ALIASES}
    if isinstance(section, list):
        declared_values = section
        declared = True
        explicit_map = {}
    elif isinstance(section, dict):
        declared_values = None
        declared = False
        for list_key in ("diagnosed_conditions", "known_conditions", "conditions"):
            value = section.get(list_key)
            if isinstance(value, list):
                declared_values = value
                declared = True
                break
        explicit_map = section
    else:
        return result

    if declared:
        tokens = {_normalise_token(value) for value in declared_values if isinstance(value, str)}
        for key, aliases in CONDITION_ALIASES.items():
            # A positive entry is explicit evidence. Absence from a list is not
            # proof that a condition was ruled out, so keep it unknown (None).
            if tokens.intersection(aliases):
                result[f"known_{key}"] = True

    for key, aliases in CONDITION_ALIASES.items():
        candidate_keys = {key, f"known_{key}"} | aliases
        for candidate in candidate_keys:
            raw = explicit_map.get(candidate) if isinstance(explicit_map, dict) else None
            if isinstance(raw, bool):
                result[f"known_{key}"] = raw
                break
    return result


def _extract_symptom_flags(section: Any) -> dict[str, bool | None]:
    result: dict[str, bool | None] = {f"symptom_{key}": None for key in SUPPORTED_SYMPTOMS}
    if isinstance(section, list):
        tokens = {_normalise_token(value) for value in section if isinstance(value, str)}
        for key in SUPPORTED_SYMPTOMS:
            # Symptom lists normally contain positives only; omitted symptoms
            # remain unknown unless an explicit boolean false is supplied.
            if key in tokens:
                result[f"symptom_{key}"] = True
    elif isinstance(section, dict):
        for key in SUPPORTED_SYMPTOMS:
            raw = section.get(key)
            if isinstance(raw, bool):
                result[f"symptom_{key}"] = raw
    return result


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def build_patient_rule_context(
    db: Session,
    patient_id: str,
    health_data: dict[str, Any],
    *,
    medical_history: Any = None,
    family_history: Any = None,
    symptoms: Any = None,
    medication_history_status: str = "not_provided",
    medication_history: Any = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Return only schema-allow-listed fields required by approved rules.

    Historical measurements are considered only when their status is exactly
    ``verified``. Patient-entered/unverified historical values cannot suppress
    a suggested discussion topic or satisfy a rule requiring a verified result.
    """
    context = {
        key: value for key, value in (health_data or {}).items()
        if key in HealthInput.model_fields
    }
    context.update(_extract_condition_flags(medical_history))
    context.update(_extract_symptom_flags(symptoms))

    # A documented structured family-history flag may supplement the typed
    # HealthInput field. Missing is left unknown rather than treated as false.
    if isinstance(family_history, dict):
        for key in SUPPORTED_FAMILY_HISTORY:
            value = family_history.get(key)
            if isinstance(value, bool):
                context[f"family_history_{key}"] = value

    # Do not infer disease, treatment or eligibility from medication names.
    # Rules may only see whether the patient reported a medication list and
    # the number of entries by patient-declared status.
    entries = medication_history if isinstance(medication_history, list) else []
    counts = {"current": 0, "discontinued": 0, "historical": 0}
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        status = entry.get("status")
        if status in counts:
            counts[status] += 1
    known_medication_status = medication_history_status in {"reported", "none_reported"}
    context.update({
        "medication_history_status": medication_history_status,
        "has_current_medications": (counts["current"] > 0) if known_medication_status else None,
        "current_medication_count": counts["current"] if known_medication_status else None,
        "has_discontinued_medications": (counts["discontinued"] > 0) if known_medication_status else None,
        "discontinued_medication_count": counts["discontinued"] if known_medication_status else None,
        "has_historical_medications": (counts["historical"] > 0) if known_medication_status else None,
        "historical_medication_count": counts["historical"] if known_medication_status else None,
    })

    rows = db.scalars(select(PatientMeasurement).where(
        PatientMeasurement.patient_id == patient_id,
        PatientMeasurement.code.in_(sorted(MEASUREMENT_CONTEXT_CODES)),
        PatientMeasurement.verification_status == "verified",
    )).all()

    by_code: dict[str, list[PatientMeasurement]] = {}
    for row in rows:
        by_code.setdefault(row.code, []).append(row)

    now_utc = _as_utc(now or datetime.now(timezone.utc))
    for code in MEASUREMENT_CONTEXT_CODES:
        verified = by_code.get(code, [])
        latest = max(
            verified,
            key=lambda row: _as_utc(row.measured_at) or _as_utc(row.created_at) or datetime.min.replace(tzinfo=timezone.utc),
            default=None,
        )
        context[f"has_verified_{code}"] = latest is not None
        context[f"latest_verified_{code}"] = float(latest.value) if latest is not None else None
        measured_at = _as_utc(latest.measured_at) if latest is not None else None
        context[f"has_dated_verified_{code}"] = measured_at is not None
        if measured_at is not None and now_utc is not None and measured_at <= now_utc:
            context[f"days_since_latest_verified_{code}"] = int((now_utc - measured_at).total_seconds() // 86400)
        else:
            context[f"days_since_latest_verified_{code}"] = None

    return context
