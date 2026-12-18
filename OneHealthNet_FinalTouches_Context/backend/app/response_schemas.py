from __future__ import annotations
from typing import Any
from pydantic import BaseModel, ConfigDict, Field

class FlexibleResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

class SourceCountsResponse(FlexibleResponse):
    total: int = 0
    by_review_status: dict[str, int] = Field(default_factory=dict)
    by_legacy_reuse_permission: dict[str, int] = Field(default_factory=dict)

class SourceRightsCountsResponse(FlexibleResponse):
    total: int = 0
    by_review_status: dict[str, int] = Field(default_factory=dict)
    by_verified_deployment_context: dict[str, int] = Field(default_factory=dict)
    current_deployment_context: str = "unknown"
    activity_cleared_source_counts: dict[str, int] = Field(default_factory=dict)

class ExcerptCountsResponse(FlexibleResponse):
    total: int = 0
    by_review_status: dict[str, int] = Field(default_factory=dict)

class ExcerptReferenceCountsResponse(FlexibleResponse):
    total: int = 0
    distinct_excerpts_with_references: int = 0

class RuleCountsResponse(FlexibleResponse):
    total: int = 0
    by_approval_status: dict[str, int] = Field(default_factory=dict)

class ClinicalKnowledgeStatusResponse(FlexibleResponse):
    sources: SourceCountsResponse
    source_rights: SourceRightsCountsResponse
    excerpts: ExcerptCountsResponse
    excerpt_references: ExcerptReferenceCountsResponse
    recommendation_rules: RuleCountsResponse
    approved_content_present: bool
    retrieval_method: str
    embedding_model: str
    embedding_enabled: bool
    embedding_package_installed: bool
    rights_authorized_sources: int
    rights_excerpt_display_sources: int
    embedded_excerpts: int
    explainability_method: str
    llm: dict[str, Any] = Field(default_factory=dict)
    message: str

class EvidenceReferenceResponse(FlexibleResponse):
    excerpt_id: str | None = None
    source_id: str | None = None
    source_code: str | None = None
    source_title: str | None = None
    issuing_organization: str | None = None
    version: str | None = None
    jurisdiction: str | None = None
    source_url: str | None = None
    section_title: str | None = None
    page_reference: str | int | None = None
    language: str | None = None
    excerpt: str | None = None
    retrieval_method: str | None = None
    retrieval_rank: int | None = None
    reference_metadata: dict[str, Any] = Field(default_factory=dict)

class EvidenceGuidanceItemResponse(FlexibleResponse):
    code: str | None = None
    category: str | None = None
    title: str | None = None
    explanation: str | None = None
    safety_notes: str | None = None
    content_version: str | None = None
    triggering_features: list[dict[str, Any]] = Field(default_factory=list)
    evidence: list[EvidenceReferenceResponse] = Field(default_factory=list)
    retrieval_method: str | None = None
    status: str | None = None
    not_a_test_order: bool = True

class EvidenceGuidanceResponse(FlexibleResponse):
    status: str = "not_available"
    items: list[EvidenceGuidanceItemResponse] = Field(default_factory=list)
    retrieval_method: str | None = None
    message: str | None = None

class AssessmentDiseaseResultResponse(FlexibleResponse):
    disease: str
    name: str
    guideline: str = ""
    risk: float | None = None
    level: str = "Unavailable"
    top_factors: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    explanations: dict[str, Any] = Field(default_factory=dict)
    evidence_guidance: EvidenceGuidanceResponse = Field(default_factory=EvidenceGuidanceResponse)

class AssessmentConsentResponse(FlexibleResponse):
    status: str
    document_version: str
    signed_at: str | None = None

class PatientMeasurementResponse(FlexibleResponse):
    code: str
    value: float
    unit: str
    source: str
    verification_status: str

class AssessmentDetailResponse(FlexibleResponse):
    id: str
    status: str
    created_at: str
    completed_at: str | None = None
    model_version: str | None = None
    country_code: str | None = None
    language: str | None = None
    chief_concern: str | None = None
    symptoms: dict[str, Any] = Field(default_factory=dict)
    medical_history: dict[str, Any] = Field(default_factory=dict)
    family_history: dict[str, Any] = Field(default_factory=dict)
    medication_history_status: str = "not_provided"
    medication_history: list[dict[str, Any]] = Field(default_factory=list)
    input_snapshot: dict[str, Any] = Field(default_factory=dict)
    completeness: dict[str, Any] = Field(default_factory=dict)
    consent: AssessmentConsentResponse | None = None
    measurements: list[PatientMeasurementResponse] = Field(default_factory=list)
    results: list[AssessmentDiseaseResultResponse] = Field(default_factory=list)

class AssessmentHistoryItemResponse(FlexibleResponse):
    id: str
    status: str
    created_at: str
    completed_at: str | None = None
    model_version: str | None = None
    results: list[AssessmentDiseaseResultResponse] = Field(default_factory=list)

class AssessmentHistoryResponse(FlexibleResponse):
    items: list[AssessmentHistoryItemResponse] = Field(default_factory=list)
    count: int
    limit: int

class DevRagPreviewResponse(FlexibleResponse):
    report_type: str
    schema_version: int
    case_id: str
    evaluation_date: str
    index_document_count: int
    rule_count: int
    valid_rule_match_count: int
    matched_rule_codes: list[str] = Field(default_factory=list)
    preview_rule_codes: list[str] = Field(default_factory=list)
    risk_score_priority_enabled: bool
    risk_score_priority_note: str
    suggestions: list[dict[str, Any]] = Field(default_factory=list)
    consolidated_investigation_candidates: list[dict[str, Any]] = Field(default_factory=list)
    withheld_investigation_candidates: list[dict[str, Any]] = Field(default_factory=list)
    suppressed_investigation_candidates: list[dict[str, Any]] = Field(default_factory=list)
    invalid_rules: list[dict[str, Any]] = Field(default_factory=list)
    missing_linked_excerpt_ids: dict[str, list[str]] = Field(default_factory=dict)
    ambiguous_linked_excerpt_ids: dict[str, list[str]] = Field(default_factory=dict)
    abstained: bool
    source_access_mode: str
    development_only: bool
    synthetic_only: bool
    patient_visible: bool
    not_a_test_order: bool
    assessment_id: str
    risk_score_source: str
    limitations: list[str] = Field(default_factory=list)
