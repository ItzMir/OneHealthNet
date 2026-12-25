from contextlib import asynccontextmanager
from datetime import datetime, timezone
import importlib.util

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect as sqlalchemy_inspect, select, text
from sqlalchemy.orm import Session

from .core.config import get_settings
from .response_schemas import ClinicalKnowledgeStatusResponse
from .core.dependencies import get_current_user, require_roles
from .db.bootstrap import ensure_system_roles
from .db.models import GuidelineExcerpt, GuidelineExcerptReference, GuidelineSource, RecommendationDefinition, User, UserProfile
from .db.rights_models import GuidelineSourceRights
from .db.session import SessionLocal, get_db
from .diseases_meta import DISEASES, DISEASE_ORDER
from .document_extraction import extract_from_upload
from .ml_service import get_ml_service
from .routers import account, auth, assessments, dev_rag_preview
from .services.explainability import explain_for_request
from .services.recommendation_engine import generate_evidence_guidance, validate_recommendation_rule
from .services.llm_service import get_llm_status
from .services.source_rights import can_source_activity, current_deployment_context
from .schemas import DocumentExtractionResponse, HealthInput, PredictResponse

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Database tables must be created by the initial migration before startup.
    with SessionLocal() as db:
        db.execute(text("SELECT 1"))
        ensure_system_roles(db)
    yield


app = FastAPI(
    title="OneHealthNet API",
    description="AI-assisted chronic-disease screening and patient-preparation services.",
    version="3.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"],
)

app.include_router(auth.router)
app.include_router(account.router)
app.include_router(assessments.router)
app.include_router(dev_rag_preview.router)


@app.get("/api/health")
def health_check(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "service": "OneHealthNet API", "database": "connected"}


@app.get("/api/health/model")
def model_health():
    service = get_ml_service()
    return {
        "status": "ok",
        "model": "OneHealth-Net v3",
        "ensemble": "4-seed mean (42, 123, 456, 789)",
        "features": len(service.all_features),
    }


@app.get("/api/admin/database/overview", tags=["Administration"])
def database_overview(
    user: User = Depends(require_roles("platform_admin")),
    db: Session = Depends(get_db),
):
    """Read-only schema overview and row counts; never returns patient records."""
    connection = db.connection()
    inspector = sqlalchemy_inspect(connection)
    tables = sorted(inspector.get_table_names())
    quote = db.get_bind().dialect.identifier_preparer.quote
    table_rows = []
    for table in tables:
        count = connection.execute(text(f"SELECT COUNT(*) FROM {quote(table)}")).scalar_one()
        columns = inspector.get_columns(table)
        table_rows.append({
            "name": table,
            "row_count": int(count),
            "columns": [
                {"name": col["name"], "type": str(col["type"]), "nullable": bool(col.get("nullable", True)),
                 "primary_key": bool(col.get("primary_key", False))}
                for col in columns
            ],
            "foreign_keys": [
                {"columns": fk.get("constrained_columns", []), "references_table": fk.get("referred_table"),
                 "references_columns": fk.get("referred_columns", [])}
                for fk in inspector.get_foreign_keys(table)
            ],
        })
    try:
        migration = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one_or_none()
    except Exception:
        migration = None
    return {"database_dialect": db.get_bind().dialect.name, "migration_revision": migration, "table_count": len(tables), "tables": table_rows}


@app.get("/api/clinical-knowledge/status", response_model=ClinicalKnowledgeStatusResponse, tags=["Clinical knowledge"])
def clinical_knowledge_status(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Non-sensitive inventory of clinical approval and source-rights readiness."""
    sources = db.scalars(select(GuidelineSource)).all()
    excerpts = db.scalars(select(GuidelineExcerpt)).all()
    definitions = db.scalars(select(RecommendationDefinition)).all()
    provenance_references = db.scalars(select(GuidelineExcerptReference)).all()
    rights_rows = db.scalars(select(GuidelineSourceRights)).all()

    by_status = lambda rows, field: {
        status: sum(1 for row in rows if getattr(row, field) == status)
        for status in sorted({getattr(row, field) for row in rows})
    }
    rights_by_source = {row.guideline_source_id: row for row in rights_rows}
    sources_by_id = {row.id: row for row in sources}
    excerpts_by_id = {row.id: row for row in excerpts}
    deployment_context = current_deployment_context()
    activities = (
        "text_extraction", "full_text_storage", "embedding",
        "internal_retrieval", "excerpt_display",
    )
    activity_source_counts = {
        activity: sum(
            1 for source in sources
            if can_source_activity(source, rights_by_source.get(source.id), activity, deployment_context)
        )
        for activity in activities
    }

    now = datetime.now(timezone.utc)
    approved_content_present = False
    for definition in definitions:
        if (
            definition.approval_status != "approved"
            or not definition.guideline_source_id
            or not validate_recommendation_rule(definition.rule_conditions or {})
        ):
            continue
        source = sources_by_id.get(definition.guideline_source_id)
        evidence_ids = definition.evidence_excerpt_ids or []
        if not source or not isinstance(evidence_ids, list) or not evidence_ids:
            continue
        starts, ends = source.effective_from, source.effective_to
        if starts and starts.tzinfo is None:
            starts = starts.replace(tzinfo=timezone.utc)
        if ends and ends.tzinfo is None:
            ends = ends.replace(tzinfo=timezone.utc)
        source_is_current = (starts is None or starts <= now) and (ends is None or ends > now)
        source_is_in_scope = str(source.jurisdiction).upper() in {"BD", "GLOBAL", "INTL"}
        rights = rights_by_source.get(source.id)
        source_is_retrievable = (
            source.review_status == "approved"
            and source_is_current
            and source_is_in_scope
            and can_source_activity(source, rights, "internal_retrieval", deployment_context)
            and can_source_activity(source, rights, "excerpt_display", deployment_context)
        )
        if not source_is_retrievable:
            continue
        linked_excerpts = [excerpts_by_id.get(excerpt_id) for excerpt_id in evidence_ids]
        exact_approved_evidence = all(
            excerpt is not None
            and excerpt.guideline_source_id == source.id
            and excerpt.review_status == "approved"
            and bool((excerpt.excerpt_text or "").strip())
            for excerpt in linked_excerpts
        )
        if exact_approved_evidence:
            approved_content_present = True
            break

    return {
        "sources": {
            "total": len(sources),
            "by_review_status": by_status(sources, "review_status"),
            "by_legacy_reuse_permission": by_status(sources, "reuse_permission_status"),
        },
        "source_rights": {
            "total": len(rights_rows),
            "by_review_status": by_status(rights_rows, "rights_review_status"),
            "by_verified_deployment_context": by_status(rights_rows, "verified_deployment_context"),
            "current_deployment_context": deployment_context,
            "activity_cleared_source_counts": activity_source_counts,
        },
        "excerpts": {"total": len(excerpts), "by_review_status": by_status(excerpts, "review_status")},
        "excerpt_references": {
            "total": len(provenance_references),
            "distinct_excerpts_with_references": len({row.excerpt_id for row in provenance_references}),
        },
        "recommendation_rules": {
            "total": len(definitions),
            "by_approval_status": by_status(definitions, "approval_status"),
        },
        "approved_content_present": approved_content_present,
        "retrieval_method": "multilingual-e5-small + TF-IDF reciprocal-rank fusion (TF-IDF fallback)",
        "embedding_model": settings.RAG_EMBEDDING_MODEL,
        "embedding_enabled": settings.RAG_ENABLE_EMBEDDINGS,
        "embedding_package_installed": importlib.util.find_spec("sentence_transformers") is not None,
        # Retained for API compatibility; this count is now calculated by the
        # central rights policy rather than the legacy reuse-permission column.
        "rights_authorized_sources": activity_source_counts["internal_retrieval"],
        "rights_excerpt_display_sources": activity_source_counts["excerpt_display"],
        "embedded_excerpts": sum(
            1 for row in excerpts
            if bool(row.embedding_json) and row.embedding_model == settings.RAG_EMBEDDING_MODEL
        ),
        "explainability_method": settings.EXPLAINABILITY_METHOD,
        "llm": get_llm_status(),
        "message": (
            "The local Ollama model can draft clinician-review summaries of approved topics and educational "
            "appointment-preparation content from minimal structured context. It cannot diagnose, select tests, "
            "or direct treatment. Rights permission and clinical approval remain separate gates."
        ),
    }


def _public_disease_summary(disease: dict) -> dict:
    """Expose descriptive catalogue fields only; do not serve old unreviewed advice."""
    allowed_fields = ("id", "name", "short_description", "description")
    return {key: disease[key] for key in allowed_fields if key in disease}


@app.get("/api/diseases")
def list_diseases():
    return {"diseases": [_public_disease_summary(DISEASES[d]) for d in DISEASE_ORDER]}


@app.get("/api/diseases/{disease_id}")
def get_disease(disease_id: str):
    if disease_id not in DISEASES:
        raise HTTPException(status_code=404, detail="Disease information was not found.")
    return _public_disease_summary(DISEASES[disease_id])


@app.post("/api/predict")
def predict(
    payload: HealthInput,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Return model screening estimates, signed attributions and evidence-gated guidance.

    This compatibility endpoint does NOT yet create server-side assessment or
    prediction records. Those writes are intentionally deferred until the
    explicit patient consent/record workflow is implemented.
    """
    service = get_ml_service()
    data = payload.model_dump(exclude_unset=False)
    results, imputed_fields, workflow_trace = service.predict_all(data)

    explanation_by_disease, explanation_error = explain_for_request(service, data, top_k=8)

    user_profile = db.scalar(select(UserProfile).where(UserProfile.user_id == user.id))
    response_language = user_profile.preferred_language if user_profile else "en"
    enriched_results = []
    for result in results:
        row = dict(result)
        disease_key = row.get("disease")
        explanation = explanation_by_disease.get(disease_key, {
            "method": "unavailable",
            "attributions": [],
            "top_positive": [],
            "top_negative": [],
            "limitations": ["The model estimate is available, but an attribution could not be calculated for this request."],
        })
        if explanation_error:
            explanation["warning"] = explanation_error
        row["explanations"] = explanation
        row["top_factors"] = [
            item["feature_name"] for item in (explanation.get("top_positive", []) + explanation.get("top_negative", []))
        ][:8]
        # Never expose the old unreviewed static recommendations from disease metadata.
        row["recommendations"] = []
        row["evidence_guidance"] = generate_evidence_guidance(
            db,
            disease_key,
            row.get("level", ""),
            explanation,
            health_data=data,
            language=response_language,
        )
        enriched_results.append(row)

    if explanation_error:
        workflow_trace = dict(workflow_trace or {})
        workflow_trace["explainability_warning"] = explanation_error

    return {
        "results": enriched_results,
        "imputed_fields": imputed_fields,
        "workflow_trace": workflow_trace,
        "clinical_guidance_notice": (
            "Suggestions are shown only when a clinician-approved rule matches observed model inputs "
            "and links to currently approved evidence. No suggestions are generated from attributions alone."
        ),
    }


@app.post("/api/extract-document", response_model=DocumentExtractionResponse)
async def extract_document(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
):
    # Temporary compatibility route. Phase 2 will persist files in private storage,
    # attach them to a patient record and add malware/content scanning.
    contents = await file.read(settings.MAX_UPLOAD_BYTES + 1)
    if len(contents) > settings.MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File too large.")
    if not contents:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")
    result = extract_from_upload(contents, file.filename or "upload")
    return {
        "extracted": result.extracted,
        "matched_lines": result.matched_lines,
        "fields_found": len(result.extracted),
        "used_ocr": result.used_ocr,
        "raw_text_preview": result.raw_text_preview,
        "field_details": result.field_details,
        "date_mentions": result.date_mentions,
        "warning": result.warning,
    }
