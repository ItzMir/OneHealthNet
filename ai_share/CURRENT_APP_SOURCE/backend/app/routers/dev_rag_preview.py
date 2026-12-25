from __future__ import annotations

from datetime import date
import json
from functools import lru_cache
from math import isfinite
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.dependencies import get_current_user
from ..db.models import Assessment, PatientProfile, Prediction, User
from ..db.session import get_db
from ..dev_rag_post_prediction_catalogue import CatalogueError, build_post_prediction_catalogue
from ..dev_rag_feature_investigation_matcher import build_feature_investigation_suggestions
from ..services.patient_context import MEASUREMENT_CONTEXT_CODES, build_patient_rule_context

router = APIRouter(prefix="/api/dev/rag", tags=["Development RAG preview"])


class DevRagPreviewRequest(BaseModel):
    # Required acknowledgement: this endpoint accepts synthetic assessment data only.
    synthetic_only: Literal[True]


@lru_cache(maxsize=2)
def _load_index_cached(index_path: str):
    from app.dev_rag_stage1_evaluator import DevRagIndex
    return DevRagIndex.load(index_path)


def _simulator_context(context: dict[str, Any], simulator_module: Any) -> dict[str, Any]:
    """Map the app's structured context into the simulator's explicit type allow-list."""
    numeric_fields = simulator_module.NUMERIC_FIELDS
    string_fields = simulator_module.STRING_FIELDS
    boolean_prefixes = simulator_module.BOOLEAN_PREFIXES
    allowed_fields = simulator_module.ALLOWED_CONTEXT_FIELDS
    category_maps = {
        "sex": {1: "male", 2: "female"},
        "smoking_status": {1: "never", 2: "former", 3: "current"},
        "alcohol_use": {1: "none", 2: "moderate", 3: "heavy"},
        "physical_activity": {1: "low", 2: "moderate", 3: "high"},
    }

    cleaned: dict[str, Any] = {}
    for key, value in context.items():
        if value is None or key not in allowed_fields:
            continue
        if key in category_maps:
            mapped = category_maps[key].get(value)
            if mapped is not None and key in string_fields:
                cleaned[key] = mapped
            continue
        if key == "family_history_diabetes" and value in (0, 1):
            cleaned[key] = bool(value)
            continue
        if key.startswith(("days_since_latest_verified_", "latest_verified_")):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                continue
            if isfinite(float(value)):
                cleaned[key] = value
            continue
        if key in numeric_fields:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                continue
            if isfinite(float(value)):
                cleaned[key] = value
            continue
        if key in string_fields:
            if isinstance(value, str) and len(value) <= 100:
                cleaned[key] = value
            continue
        if key.startswith(boolean_prefixes) and isinstance(value, bool):
            cleaned[key] = value

    # No verified result in the app's record means "unknown in the record",
    # not "confirmed never performed".
    for code in MEASUREMENT_CONTEXT_CODES:
        if cleaned.get(f"has_verified_{code}") is not True:
            cleaned.pop(f"has_verified_{code}", None)
            cleaned.pop(f"has_dated_verified_{code}", None)
            cleaned.pop(f"latest_verified_{code}", None)
            cleaned.pop(f"days_since_latest_verified_{code}", None)
    return cleaned


def _assert_local_dev(request: Request) -> None:
    settings = get_settings()
    if settings.APP_ENV.lower() != "development" or not settings.DEV_RAG_PREVIEW_ENABLED:
        raise HTTPException(status_code=404, detail="Development RAG preview is disabled.")
    host = request.client.host if request.client else ""
    if host not in {"127.0.0.1", "::1", "localhost", "testclient"}:
        raise HTTPException(status_code=403, detail="Development RAG preview is restricted to localhost.")


@router.post(
    "/assessments/{assessment_id}/preview",
    response_model=None,
)
def preview_assessment(
    assessment_id: str,
    payload: DevRagPreviewRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _assert_local_dev(request)
    settings = get_settings()

    patient = db.scalar(select(PatientProfile).where(PatientProfile.user_id == user.id))
    if patient is None:
        raise HTTPException(status_code=403, detail="This account does not have a patient profile.")
    assessment = db.scalar(select(Assessment).where(
        Assessment.id == assessment_id,
        Assessment.patient_id == patient.id,
    ))
    if assessment is None:
        raise HTTPException(status_code=404, detail="Assessment was not found.")

    if not settings.DEV_RAG_INDEX_DIR:
        raise HTTPException(status_code=503, detail="Set DEV_RAG_INDEX_DIR in backend .env.")
    index_dir = Path(settings.DEV_RAG_INDEX_DIR).expanduser().resolve()
    if not index_dir.is_dir():
        raise HTTPException(status_code=503, detail=f"Development RAG index directory not found: {index_dir}")
    rules_path = (
        Path(settings.DEV_RAG_RULES_PATH).expanduser().resolve()
        if settings.DEV_RAG_RULES_PATH else index_dir / "rules.json"
    )
    if not rules_path.is_file():
        raise HTTPException(status_code=503, detail=f"Development RAG rules file not found: {rules_path}")
    try:
        rules_document = json.loads(rules_path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=503, detail=f"Development RAG rules file is invalid ({type(exc).__name__}).") from exc
    is_unified_bundle = isinstance(rules_document, dict) and rules_document.get("schema_version") == 2
    if is_unified_bundle:
        feature_rules_source = rules_document
    else:
        feature_rules_source = index_dir / "feature_investigation_rules.json"
        if not feature_rules_source.is_file():
            raise HTTPException(status_code=503, detail=f"Feature investigation rules file not found: {feature_rules_source}")

    stored_medications = assessment.medication_history_json
    if isinstance(stored_medications, dict):
        medication_status = stored_medications.get("status", "not_provided")
        medication_entries = stored_medications.get("entries", [])
    elif isinstance(stored_medications, list):
        medication_entries = stored_medications
        medication_status = "reported" if medication_entries else "not_provided"
    else:
        medication_entries = []
        medication_status = "not_provided"

    patient_context = build_patient_rule_context(
        db,
        patient.id,
        assessment.input_snapshot or {},
        medical_history=assessment.medical_history_json or {},
        family_history=assessment.family_history_json or {},
        symptoms=assessment.symptoms_json or {},
        medication_history_status=medication_status,
        medication_history=medication_entries,
        now=assessment.completed_at or assessment.created_at,
    )

    try:
        from app import dev_rag_feature_simulator as simulator
        from app.dev_rag_stage1_evaluator import load_rules
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Local development simulator modules are unavailable ({type(exc).__name__}).",
        ) from exc

    context = _simulator_context(patient_context, simulator)
    predictions = db.scalars(select(Prediction).where(
        Prediction.assessment_id == assessment.id
    )).all()
    risk_scores: dict[str, dict[str, Any]] = {}
    for prediction in predictions:
        if prediction.probability is None:
            continue
        probability = float(prediction.probability)
        if isfinite(probability) and 0.0 <= probability <= 1.0:
            # The simulator priority adapter consumes `score`, not `risk`.
            # Scores only order eligible candidates; they do not trigger rules.
            risk_scores[prediction.disease_key] = {
                "score": probability,
                "level": prediction.risk_level,
            }

    try:
        index = _load_index_cached(str(index_dir))
        rules = load_rules(rules_path)
        completed_at = assessment.completed_at or assessment.created_at
        evaluated_on = completed_at.date() if completed_at else date.today()
        result = simulator.simulate_features(
            index,
            rules,
            case_id=f"synthetic-assessment-{assessment.id[:8]}",
            context=context,
            evaluation_date=evaluated_on,
            retrieval=settings.DEV_RAG_RETRIEVAL,
            top_k=settings.DEV_RAG_TOP_K,
            risk_scores=risk_scores or None,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Development RAG preview failed ({type(exc).__name__}): {exc}",
        ) from exc

    # Build the CIDE discovery catalogue server-side to attach source evidence
    # to the small feature-matched list. The full 505-record catalogue is not
    # sent to the browser and does not alter the model or create test orders.
    candidate_path = index_dir / "cide_checkpoint" / "generated_rule_candidates.json"
    report_path = index_dir / "cide_checkpoint" / "rule_discovery_report.json"
    try:
        discovery_catalogue = build_post_prediction_catalogue(
            candidate_path,
            context=context,
            risk_scores=risk_scores or None,
            report_path=report_path,
        )
        result["feature_investigation_suggestions"] = build_feature_investigation_suggestions(
            feature_rules_source,
            context=patient_context,
            catalogue=discovery_catalogue,
        )
        # The frontend's PostPredictionCandidates component already expects this
        # key. Attach the catalogue rather than returning it only as a local.
        result["post_prediction_investigation_catalogue"] = discovery_catalogue
    except CatalogueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    result["rules_bundle_summary"] = (
        {
            "schema_version": 2,
            "executable_rule_count": len(rules),
            "feature_investigation_rule_count": len(rules_document.get("feature_investigation_rules", [])),
            "unresolved_candidate_count": int((rules_document.get("metadata") or {}).get("unresolved_candidate_count", 0)),
        }
        if is_unified_bundle else {"schema_version": 1, "executable_rule_count": len(rules), "feature_investigation_rule_count": None}
    )
    result["assessment_id"] = assessment.id
    result["risk_score_source"] = "stored_assessment_predictions" if risk_scores else "not_available"
    result["development_only"] = True
    result["synthetic_only"] = True
    result["patient_visible"] = False
    result["not_a_test_order"] = True
    return result
