from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .schemas import HealthInput


CONSENT_VERSION = "screening-data-v1"

SUPPORTED_SYMPTOMS = {
    "polyuria", "polydipsia", "unintentional_weight_loss", "fatigue",
    "blurred_vision", "headache", "chest_pain", "shortness_of_breath",
    "leg_swelling", "reduced_urine_output",
}
SUPPORTED_MEDICAL_HISTORY = {
    "diabetes", "hypertension", "ckd", "dyslipidemia", "cvd",
    "metabolic_syndrome", "liver_disease",
}
SUPPORTED_FAMILY_HISTORY = {
    "diabetes", "heart_disease", "kidney_disease", "stroke",
}


class MedicationHistoryEntry(BaseModel):
    """Patient-reported medication details; never interpreted as a diagnosis."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    medication_name: str = Field(min_length=1, max_length=200)
    status: Literal["current", "discontinued", "historical"]
    strength: str | None = Field(default=None, max_length=80)
    dose: str | None = Field(default=None, max_length=80)
    route: str | None = Field(default=None, max_length=40)
    frequency: str | None = Field(default=None, max_length=120)
    started_on: date | None = None
    ended_on: date | None = None

    @field_validator("medication_name")
    @classmethod
    def medication_name_must_not_be_blank(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("Medication name cannot be blank.")
        return value

    @model_validator(mode="after")
    def dates_must_be_consistent(self):
        if self.started_on and self.ended_on and self.ended_on < self.started_on:
            raise ValueError("Medication end date cannot be before its start date.")
        if self.status == "current" and self.ended_on is not None:
            raise ValueError("A current medication cannot have an end date.")
        return self


class AssessmentCreateRequest(BaseModel):
    """A patient submits screening inputs only after explicitly accepting consent."""
    model_config = ConfigDict(extra="forbid")

    health_data: HealthInput
    consent_accepted: bool
    consent_version: str = Field(default=CONSENT_VERSION, min_length=1, max_length=40)
    chief_concern: str | None = Field(default=None, max_length=2000)
    symptoms: dict[str, bool | None] = Field(default_factory=dict)
    medical_history: dict[str, bool | None] = Field(default_factory=dict)
    family_history: dict[str, bool | None] = Field(default_factory=dict)
    medication_history_status: Literal["not_provided", "none_reported", "reported"] = "not_provided"
    medication_history: list[MedicationHistoryEntry] = Field(default_factory=list, max_length=30)

    @field_validator("symptoms", "medical_history", "family_history")
    @classmethod
    def structured_flags_must_use_supported_keys(cls, value, info):
        allowed = {
            "symptoms": SUPPORTED_SYMPTOMS,
            "medical_history": SUPPORTED_MEDICAL_HISTORY,
            "family_history": SUPPORTED_FAMILY_HISTORY,
        }[info.field_name]
        unknown = sorted(set(value) - allowed)
        if unknown:
            raise ValueError(f"Unsupported {info.field_name} field(s): {', '.join(unknown)}")
        return value

    @model_validator(mode="after")
    def medication_status_must_match_entries(self):
        if self.medication_history_status == "reported" and not self.medication_history:
            raise ValueError("Add at least one medication or select a different medication-history status.")
        if self.medication_history_status != "reported" and self.medication_history:
            raise ValueError("Medication entries require medication_history_status='reported'.")
        return self
