from typing import Optional

from pydantic import BaseModel, Field


class HealthInput(BaseModel):
    """All fields optional. Missing raw OneHealth-Net features are handled by
    the saved per-seed median imputers used by the training pipeline."""

    # Demographics
    age: Optional[float] = Field(None, ge=1, le=120)
    sex: Optional[int] = Field(None, description="1 = Male, 2 = Female")
    race_ethnicity: Optional[int] = None

    # Anthropometrics
    weight: Optional[float] = None
    height: Optional[float] = None
    bmi: Optional[float] = None
    waist_circumference: Optional[float] = None
    hip_circumference: Optional[float] = None

    # Vitals
    systolic_bp: Optional[float] = None
    diastolic_bp: Optional[float] = None
    pulse_rate: Optional[float] = None

    # Labs — common
    fasting_glucose: Optional[float] = None
    hba1c: Optional[float] = None
    creatinine: Optional[float] = None
    blood_urea_nitrogen: Optional[float] = None
    albumin: Optional[float] = None
    total_protein: Optional[float] = None
    calcium: Optional[float] = None
    sodium: Optional[float] = None
    potassium: Optional[float] = None
    chloride: Optional[float] = None
    total_bilirubin: Optional[float] = None
    alp: Optional[float] = None
    alt: Optional[float] = None
    ast: Optional[float] = None
    ggt: Optional[float] = None
    phosphorus: Optional[float] = None
    bicarbonate: Optional[float] = None
    uric_acid: Optional[float] = None
    iron: Optional[float] = None
    globulin: Optional[float] = None
    creatine_kinase: Optional[float] = None
    lactate_dehydrogenase: Optional[float] = None
    osmolality: Optional[float] = None

    # Lipids
    total_cholesterol: Optional[float] = None
    hdl: Optional[float] = None
    triglycerides: Optional[float] = None
    ldl: Optional[float] = None

    # Additional
    insulin: Optional[float] = None
    hs_crp: Optional[float] = None
    urine_albumin_creatinine_ratio: Optional[float] = None
    wbc: Optional[float] = None
    hemoglobin: Optional[float] = None
    platelet: Optional[float] = None
    neutrophil_pct: Optional[float] = None
    lymphocyte_pct: Optional[float] = None
    smoking_status: Optional[int] = None
    alcohol_use: Optional[int] = None
    physical_activity: Optional[int] = None
    family_history_diabetes: Optional[int] = None

    class Config:
        extra = "allow"  # tolerate extra fields (e.g. derived ones sent by mistake)


class DiseaseResult(BaseModel):
    disease: str
    name: str
    guideline: str
    risk: Optional[float] = None
    level: str
    top_factors: list[str]
    recommendations: list[str]
    error: Optional[str] = None


class PredictResponse(BaseModel):
    results: list[DiseaseResult]
    imputed_fields: list[str]
    workflow_trace: dict


class DocumentExtractionResponse(BaseModel):
    extracted: dict[str, float]
    matched_lines: dict[str, str]
    fields_found: int
    used_ocr: bool
    raw_text_preview: str
    field_details: dict[str, dict] = Field(default_factory=dict)
    date_mentions: list[str] = Field(default_factory=list)
    warning: Optional[str] = None
