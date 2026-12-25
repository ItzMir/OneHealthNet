"""Authenticated, consent-gated patient assessment persistence.

All queries are scoped to the authenticated user's PatientProfile. This module
persists the inputs, consent record, model outputs, signed attributions and
rule/evidence retrieval trace. It deliberately does not create diagnoses,
orders, prescriptions or clinician approvals.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..assessment_schemas import AssessmentCreateRequest, CONSENT_VERSION
from ..response_schemas import AssessmentDetailResponse, AssessmentHistoryResponse
from ..core.dependencies import get_current_user
from ..db.models import (
    Assessment, AssessmentAnswer, ConsentRecord, PatientMeasurement,
    PatientProfile, Prediction, RecommendationItem, RecommendationSet,
    User, UserProfile,
)
from ..db.session import get_db
from ..diseases_meta import DISEASES
from ..ml_service import get_ml_service
from ..schemas import HealthInput
from ..services.audit import write_audit
from ..services.explainability import explain_for_request
from ..services.recommendation_engine import generate_evidence_guidance
from ..services.llm_service import attach_patient_explanation_drafts
from ..services.preparation_guide import generate_personalized_preparation_guide
from ..services.patient_context import build_patient_rule_context

router = APIRouter(prefix="/api/assessments", tags=["Patient assessments"])
MODEL_VERSION = "OneHealthNet-v3-ensemble-42-123-456-789"

# Units match the assessment form's labels. Demographic/categorical fields are
# persisted as answers, not treated as physical measurements.
MEASUREMENT_UNITS = {
    "weight": "kg", "height": "cm", "bmi": "kg/m²",
    "waist_circumference": "cm", "hip_circumference": "cm",
    "systolic_bp": "mmHg", "diastolic_bp": "mmHg", "pulse_rate": "bpm",
    "fasting_glucose": "mg/dL", "hba1c": "%", "creatinine": "mg/dL",
    "blood_urea_nitrogen": "mg/dL", "albumin": "g/dL",
    "total_cholesterol": "mg/dL", "hdl": "mg/dL", "triglycerides": "mg/dL",
    "ldl": "mg/dL", "alt": "U/L", "ast": "U/L", "ggt": "U/L",
    "hs_crp": "mg/L", "insulin": "µU/mL",
    "urine_albumin_creatinine_ratio": "mg/g", "wbc": "10³/µL",
    "hemoglobin": "g/dL", "platelet": "10³/µL", "total_protein": "g/dL",
    "calcium": "mg/dL", "sodium": "mmol/L", "potassium": "mmol/L",
    "chloride": "mmol/L", "bicarbonate": "mmol/L", "phosphorus": "mg/dL",
    "uric_acid": "mg/dL", "iron": "µg/dL", "globulin": "g/dL",
    "total_bilirubin": "mg/dL", "alp": "U/L", "creatine_kinase": "IU/L",
    "lactate_dehydrogenase": "IU/L", "osmolality": "mmol/kg",
    "neutrophil_pct": "%", "lymphocyte_pct": "%",
}

SECTION_BY_FIELD = {
    "age": "demographics", "sex": "demographics", "race_ethnicity": "demographics",
    "weight": "anthropometrics", "height": "anthropometrics", "bmi": "anthropometrics",
    "waist_circumference": "anthropometrics", "hip_circumference": "anthropometrics",
    "systolic_bp": "vitals", "diastolic_bp": "vitals", "pulse_rate": "vitals",
    "smoking_status": "lifestyle", "alcohol_use": "lifestyle",
    "physical_activity": "lifestyle", "family_history_diabetes": "family_history",
}


def _json_safe_health_data(health_data: HealthInput) -> dict[str, Any]:
    # Keep only declared fields. HealthInput tolerates legacy extra fields for
    # backwards compatibility, but arbitrary client keys are not persisted.
    values = health_data.model_dump(include=set(HealthInput.model_fields))
    for key, value in values.items():
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            if not math.isfinite(float(value)):
                raise HTTPException(status_code=422, detail=f"The value for '{key}' must be finite.")
    return values


def _prediction_result(prediction: Prediction) -> dict[str, Any]:
    disease = DISEASES.get(prediction.disease_key, {})
    stored = prediction.explanation_json or {}
    explanation = stored.get("explanation", {})
    guidance = stored.get("evidence_guidance", {
        "status": "not_available", "items": [],
        "message": "Evidence guidance was not stored for this assessment.",
    })
    top_factors = [
        row.get("feature_name")
        for row in (explanation.get("top_positive", []) + explanation.get("top_negative", []))
        if row.get("feature_name")
    ][:8]
    return {
        "disease": prediction.disease_key,
        "name": disease.get("name", prediction.disease_key),
        "guideline": disease.get("guideline", ""),
        "risk": prediction.probability,
        "level": prediction.risk_level or "Unavailable",
        "top_factors": top_factors,
        "recommendations": [],
        "explanations": explanation,
        "evidence_guidance": guidance,
    }


def _get_patient_profile(db: Session, user: User) -> PatientProfile:
    patient = db.scalar(select(PatientProfile).where(PatientProfile.user_id == user.id))
    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account does not have a patient profile. Contact the platform administrator.",
        )
    return patient


def _owned_assessment(db: Session, user: User, assessment_id: str) -> Assessment:
    patient = _get_patient_profile(db, user)
    assessment = db.scalar(select(Assessment).where(
        Assessment.id == assessment_id,
        Assessment.patient_id == patient.id,
    ))
    if assessment is None:
        # Do not reveal whether another patient's record exists.
        raise HTTPException(status_code=404, detail="Assessment was not found.")
    return assessment


@router.post("", status_code=status.HTTP_201_CREATED)
def create_assessment(
    payload: AssessmentCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not payload.consent_accepted:
        raise HTTPException(status_code=400, detail="Consent is required before saving and analyzing this assessment.")
    if payload.consent_version != CONSENT_VERSION:
        raise HTTPException(status_code=400, detail="The consent version is outdated. Refresh the page and review the current notice.")

    patient = _get_patient_profile(db, user)
    profile = db.scalar(select(UserProfile).where(UserProfile.user_id == user.id))
    health_data = _json_safe_health_data(payload.health_data)

    # The model is run before opening the write transaction so a model failure
    # cannot leave a partial consent or draft assessment behind.
    try:
        service = get_ml_service()
        results, imputed_fields, workflow_trace = service.predict_all(health_data)
    except Exception as exc:  # noqa: BLE001 - return a generic service error
        raise HTTPException(status_code=503, detail="The screening model is temporarily unavailable. No assessment was saved.") from exc

    explanation_by_disease, explanation_warning = explain_for_request(service, health_data, top_k=8)

    language = profile.preferred_language if profile else "en"
    country_code = profile.country_code if profile else "BD"
    now = datetime.now(timezone.utc)

    # Rules can use structured patient history and prior clinician-verified
    # measurements. If this context cannot be loaded, fail closed for RAG
    # rather than accidentally suggesting a repeat test.
    medication_entries = [entry.model_dump(mode="json") for entry in payload.medication_history]
    patient_rule_context = None
    patient_context_warning = None
    try:
        patient_rule_context = build_patient_rule_context(
            db, patient.id, health_data,
            medical_history=payload.medical_history,
            family_history=payload.family_history,
            symptoms=payload.symptoms,
            medication_history_status=payload.medication_history_status,
            medication_history=medication_entries,
            now=now,
        )
    except Exception as exc:  # noqa: BLE001 - fail closed for clinical retrieval
        patient_context_warning = f"Patient history context unavailable ({type(exc).__name__}). Evidence suggestions were suppressed."

    try:
        consent = ConsentRecord(
            patient_id=patient.id,
            recorded_by_user_id=user.id,
            consent_type="screening_data_processing",
            document_version=CONSENT_VERSION,
            status="granted",
            purposes=[
                "store_assessment_inputs_and_results",
                "calculate_chronic_disease_screening_estimates",
                "calculate_model_feature_attributions",
                "retrieve_clinician_approved_guideline_content",
            ],
            evidence_reference="Patient accepted the in-app screening consent notice.",
            signed_at=now,
        )
        db.add(consent)
        db.flush()

        supplied = {key: value for key, value in health_data.items() if value is not None}
        missing = [key for key, value in health_data.items() if value is None]
        assessment = Assessment(
            patient_id=patient.id,
            created_by_user_id=user.id,
            consent_record_id=consent.id,
            status="completed",
            assessment_type="chronic_disease_screening",
            country_code=country_code,
            language=language,
            chief_concern=payload.chief_concern,
            symptoms_json=payload.symptoms,
            medical_history_json=payload.medical_history,
            family_history_json=payload.family_history,
            medication_history_json={
                "status": payload.medication_history_status,
                "entries": medication_entries,
            },
            input_snapshot=health_data,
            completeness_json={
                "submitted_field_count": len(supplied),
                "available_field_count": len(health_data),
                "missing_field_codes": missing,
                "imputed_fields_reported_by_model": imputed_fields,
            },
            model_version=MODEL_VERSION,
            started_at=now,
            completed_at=now,
        )
        db.add(assessment)
        db.flush()

        # Preserve a field-level answer history; measurements carry canonical
        # units and are explicitly marked unverified until a clinician reviews.
        for field_code, value in supplied.items():
            section = SECTION_BY_FIELD.get(field_code, "laboratory_or_other")
            db.add(AssessmentAnswer(
                assessment_id=assessment.id,
                question_code=field_code,
                section_code=section,
                answer_json={"value": value},
                answer_source="patient",
                answered_by_user_id=user.id,
            ))
            unit = MEASUREMENT_UNITS.get(field_code)
            if unit and isinstance(value, (int, float)) and not isinstance(value, bool):
                db.add(PatientMeasurement(
                    patient_id=patient.id,
                    assessment_id=assessment.id,
                    entered_by_user_id=user.id,
                    code=field_code,
                    value=float(value),
                    unit=unit,
                    source="patient",
                    measured_at=now,
                    verification_status="unverified",
                ))

        # Structured health history is retained as field-level answers as well
        # as in the assessment snapshot, preserving the explicit unknown state.
        for section_code, section in (
            ("symptoms", payload.symptoms),
            ("medical_history", payload.medical_history),
            ("family_history", payload.family_history),
        ):
            for field_code, value in section.items():
                db.add(AssessmentAnswer(
                    assessment_id=assessment.id,
                    question_code=f"{section_code}.{field_code}",
                    section_code=section_code,
                    answer_json={"value": value},
                    answer_source="patient",
                    answered_by_user_id=user.id,
                ))
        db.add(AssessmentAnswer(
            assessment_id=assessment.id,
            question_code="medication_history",
            section_code="medication_history",
            answer_json={
                "status": payload.medication_history_status,
                "entries": medication_entries,
            },
            answer_source="patient",
            answered_by_user_id=user.id,
        ))
        if payload.chief_concern is not None:
            db.add(AssessmentAnswer(
                assessment_id=assessment.id,
                question_code="chief_concern",
                section_code="patient_concern",
                answer_json={"value": payload.chief_concern},
                answer_source="patient",
                answered_by_user_id=user.id,
            ))

        guidance_by_disease: dict[str, dict] = {}
        enriched_results = []
        retrieval_trace: dict[str, Any] = {}
        recommendation_item_count = 0

        for result in results:
            disease_key = result.get("disease")
            explanation = explanation_by_disease.get(disease_key, {
                "method": "unavailable", "top_positive": [], "top_negative": [],
                "limitations": [explanation_warning or "No attribution was available for this request."],
            })
            try:
                if patient_context_warning or patient_rule_context is None:
                    guidance = {
                        "status": "patient_context_unavailable", "items": [],
                        "message": patient_context_warning or "Patient history context was unavailable. No evidence suggestion was generated.",
                    }
                else:
                    # Clinical eligibility is independent of SHAP/IG. Any
                    # attribution filter is optional and explicitly present
                    # only on a clinician-authored rule.
                    guidance = generate_evidence_guidance(
                        db, disease_key, result.get("level", ""), explanation,
                        health_data=patient_rule_context,
                        language=language,
                        country_code=country_code,
                    )
            except Exception as exc:  # noqa: BLE001 - retrieval failure must not fabricate advice
                guidance = {
                    "status": "retrieval_unavailable", "items": [],
                    "message": f"Approved evidence retrieval is temporarily unavailable ({type(exc).__name__}). No suggestion was generated.",
                }

            guidance_by_disease[disease_key] = guidance
            row = dict(result)
            if explanation_warning:
                explanation["warning"] = explanation_warning
            row["explanations"] = explanation
            row["top_factors"] = [
                item["feature_name"]
                for item in (explanation.get("top_positive", []) + explanation.get("top_negative", []))
                if item.get("feature_name")
            ][:8]
            row["recommendations"] = []
            row["evidence_guidance"] = guidance
            enriched_results.append(row)

            source_ids = sorted({
                evidence.get("source_id")
                for item in guidance.get("items", [])
                for evidence in item.get("evidence", [])
                if evidence.get("source_id")
            })
            retrieval_trace[disease_key] = {
                "status": guidance.get("status"),
                "message": guidance.get("message"),
                "matched_item_count": len(guidance.get("items", [])),
                "evidence_source_ids": source_ids,
                "excerpt_ids": sorted({
                    evidence.get("excerpt_id")
                    for item in guidance.get("items", [])
                    for evidence in item.get("evidence", [])
                    if evidence.get("excerpt_id")
                }),
            }

        recommendation_set = RecommendationSet(
            assessment_id=assessment.id,
            ruleset_version="evidence-rules-v1",
            retrieval_trace=retrieval_trace,
            explanation_model=(next(iter(explanation_by_disease.values())).get("method") if explanation_by_disease else None),
            status="needs_clinician_review" if any(g.get("items") for g in guidance_by_disease.values()) else "no_approved_evidence_match",
        )
        db.add(recommendation_set)
        db.flush()

        for disease_key, guidance in guidance_by_disease.items():
            for item in guidance.get("items", []):
                evidence = item.get("evidence", [])
                db.add(RecommendationItem(
                    recommendation_set_id=recommendation_set.id,
                    category=item.get("category", "clinician_discussion"),
                    code=item.get("code", f"{disease_key}-discussion"),
                    title=item.get("title", "Discussion topic")[:240],
                    explanation=item.get("explanation", ""),
                    evidence_source_ids=sorted({e.get("source_id") for e in evidence if e.get("source_id")}),
                    safety_conditions={
                        "disease_key": disease_key,
                        "safety_notes": item.get("safety_notes"),
                        "triggering_features": item.get("triggering_features", []),
                        "not_a_test_order": True,
                    },
                    clinician_decision=None,
                ))
                recommendation_item_count += 1

        for result in enriched_results:
            disease_key = result.get("disease")
            explanation = result.get("explanations", {})
            db.add(Prediction(
                assessment_id=assessment.id,
                disease_key=disease_key,
                probability=result.get("risk"),
                risk_level=result.get("level"),
                model_name="OneHealth-Net v3",
                model_version=MODEL_VERSION,
                explanation_json={
                    "explanation": explanation,
                    "evidence_guidance": guidance_by_disease.get(disease_key, {}),
                },
                limitations_json=explanation.get("limitations", [
                    "This is a cross-sectional screening estimate, not a diagnosis or future-disease prediction.",
                    "Model attribution is not causation or a clinical test indication.",
                ]),
            ))

        write_audit(
            db,
            action="patient_assessment_completed",
            resource_type="assessment",
            actor_user_id=user.id,
            resource_id=assessment.id,
            patient_id=patient.id,
            request=request,
            details={
                "prediction_count": len(enriched_results),
                "measurement_count": sum(1 for key, value in supplied.items() if key in MEASUREMENT_UNITS and isinstance(value, (int, float))),
                "structured_history_answer_count": sum(len(section) for section in (payload.symptoms, payload.medical_history, payload.family_history)),
                "medication_entry_count": len(medication_entries),
                "medication_history_status": payload.medication_history_status,
                "recommendation_item_count": recommendation_item_count,
                "model_version": MODEL_VERSION,
            },
        )
        db.commit()

    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        raise HTTPException(status_code=500, detail="The assessment could not be saved. No partial patient record was committed.") from exc

    # Optional local-LLM language drafts run only after the database transaction
    # has committed. The service receives approved rule text and evidence only;
    # it does not receive patient inputs or model attributions. Drafts are not
    # persisted or displayed to patients until a clinician approves the wording.
    llm_draft_status = attach_patient_explanation_drafts(enriched_results, language)

    return {
        "assessment": {
            "id": assessment.id,
            "status": assessment.status,
            "created_at": assessment.created_at.isoformat() if assessment.created_at else now.isoformat(),
            "completed_at": assessment.completed_at.isoformat() if assessment.completed_at else now.isoformat(),
            "model_version": assessment.model_version,
            "recommendation_review_status": recommendation_set.status,
        },
        "results": enriched_results,
        "input_snapshot": health_data,
        "chief_concern": payload.chief_concern,
        "symptoms": payload.symptoms,
        "medical_history": payload.medical_history,
        "family_history": payload.family_history,
        "medication_history_status": payload.medication_history_status,
        "medication_history": medication_entries,
        "imputed_fields": imputed_fields,
        "workflow_trace": workflow_trace,
        "clinical_guidance_notice": (
            "Only clinician-approved rules linked to approved, current evidence can produce discussion topics. "
            "Generated topics are stored as awaiting clinician review and are not test orders or diagnoses."
        ),
        "explainability_warning": explanation_warning,
        "patient_context_warning": patient_context_warning,
        "llm_draft_status": llm_draft_status,
    }


@router.get("", response_model=AssessmentHistoryResponse)
def list_assessments(
    limit: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    patient = _get_patient_profile(db, user)
    assessments = db.scalars(
        select(Assessment)
        .where(Assessment.patient_id == patient.id)
        .order_by(Assessment.created_at.desc())
        .limit(limit)
    ).all()
    items = []
    for assessment in assessments:
        predictions = db.scalars(select(Prediction).where(Prediction.assessment_id == assessment.id)).all()
        items.append({
            "id": assessment.id,
            "status": assessment.status,
            "created_at": assessment.created_at.isoformat(),
            "completed_at": assessment.completed_at.isoformat() if assessment.completed_at else None,
            "model_version": assessment.model_version,
            "results": [_prediction_result(p) for p in sorted(predictions, key=lambda p: p.disease_key)],
        })
    return {"items": items, "count": len(items), "limit": limit}


@router.get("/{assessment_id}", response_model=AssessmentDetailResponse)
def get_assessment(
    assessment_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    assessment = _owned_assessment(db, user, assessment_id)
    predictions = db.scalars(select(Prediction).where(Prediction.assessment_id == assessment.id)).all()
    consent = db.get(ConsentRecord, assessment.consent_record_id) if assessment.consent_record_id else None
    measurements = db.scalars(select(PatientMeasurement).where(
        PatientMeasurement.assessment_id == assessment.id
    ).order_by(PatientMeasurement.code)).all()
    stored_medications = assessment.medication_history_json
    if isinstance(stored_medications, dict):
        medication_history_status = stored_medications.get("status", "not_provided")
        medication_history = stored_medications.get("entries", [])
    elif isinstance(stored_medications, list):  # legacy assessment snapshot
        medication_history_status = "reported" if stored_medications else "not_provided"
        medication_history = stored_medications
    else:
        medication_history_status = "not_provided"
        medication_history = []

    return {
        "id": assessment.id,
        "status": assessment.status,
        "created_at": assessment.created_at.isoformat(),
        "completed_at": assessment.completed_at.isoformat() if assessment.completed_at else None,
        "model_version": assessment.model_version,
        "country_code": assessment.country_code,
        "language": assessment.language,
        "chief_concern": assessment.chief_concern,
        "symptoms": assessment.symptoms_json or {},
        "medical_history": assessment.medical_history_json or {},
        "family_history": assessment.family_history_json or {},
        "medication_history_status": medication_history_status,
        "medication_history": medication_history,
        "input_snapshot": assessment.input_snapshot,
        "completeness": assessment.completeness_json,
        "consent": {
            "status": consent.status,
            "document_version": consent.document_version,
            "signed_at": consent.signed_at.isoformat() if consent and consent.signed_at else None,
        } if consent else None,
        "measurements": [
            {"code": row.code, "value": float(row.value), "unit": row.unit,
             "source": row.source, "verification_status": row.verification_status}
            for row in measurements
        ],
        "results": [_prediction_result(p) for p in sorted(predictions, key=lambda p: p.disease_key)],
    }


@router.post("/{assessment_id}/preparation-guide")
def create_preparation_guide(
    assessment_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Return an educational preparation guide for the authenticated owner."""
    assessment = _owned_assessment(db, user, assessment_id)
    predictions = db.scalars(
        select(Prediction).where(Prediction.assessment_id == assessment.id)
    ).all()
    profile = db.scalar(select(UserProfile).where(UserProfile.user_id == user.id))
    language = profile.preferred_language if profile else (assessment.language or "en")
    return generate_personalized_preparation_guide(
        assessment,
        predictions,
        language=language,
    )
