from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from .diseases_meta import DISEASES, DISEASE_ORDER
from .document_extraction import extract_from_upload
from .ml_service import get_ml_service
from .schemas import DocumentExtractionResponse, HealthInput, PredictResponse
from .research_assistant import router as research_assistant_router

app = FastAPI(
    title="OneHealth-ML API",
    description="Explainable multi-disease risk prediction using the deployed OneHealth-Net v3 four-seed ensemble.",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(research_assistant_router)

@app.get("/api/health")
def health_check():
    service = get_ml_service()
    return {"status": "ok", "model": "OneHealth-Net v3", "ensemble": "4-seed mean (42, 123, 456, 789)", "features": len(service.all_features)}


@app.get("/api/diseases")
def list_diseases():
    """Metadata for all 7 diseases: name, guideline, description, recommendations."""
    return {"diseases": [DISEASES[d] for d in DISEASE_ORDER]}


@app.get("/api/diseases/{disease_id}")
def get_disease(disease_id: str):
    if disease_id not in DISEASES:
        raise HTTPException(status_code=404, detail=f"Unknown disease '{disease_id}'")
    return DISEASES[disease_id]


@app.get("/api/research/metrics")
def research_metrics():
    """Model performance metrics (AUROC/AUPRC, CV comparison) for the research page."""
    service = get_ml_service()
    return {"metrics": service.model_metrics}


@app.post("/api/predict", response_model=PredictResponse)
def predict(payload: HealthInput):
    service = get_ml_service()
    data = payload.model_dump(exclude_unset=False)
    results, imputed_fields, workflow_trace = service.predict_all(data)
    return {"results": results, "imputed_fields": imputed_fields, "workflow_trace": workflow_trace}


@app.post("/api/extract-document", response_model=DocumentExtractionResponse)
async def extract_document(file: UploadFile = File(...)):
    """
    Accepts a prescription or lab-report file (PDF, PNG, JPG) and returns
    whichever recognizable health values it could find. Nothing here is
    applied automatically — the frontend shows these as an editable
    preview so the person confirms (or corrects) before it touches their
    assessment.
    """
    MAX_SIZE = 15 * 1024 * 1024  # 15 MB
    contents = await file.read()
    if len(contents) > MAX_SIZE:
        raise HTTPException(status_code=413, detail="File too large (15MB limit).")

    result = extract_from_upload(contents, file.filename or "upload")
    return {
        "extracted": result.extracted,
        "matched_lines": result.matched_lines,
        "fields_found": len(result.extracted),
        "used_ocr": result.used_ocr,
        "raw_text_preview": result.raw_text_preview,
        "warning": result.warning,
    }
