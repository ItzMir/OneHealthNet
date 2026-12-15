from typing import Any
from pydantic import BaseModel, ConfigDict, Field

from .schemas import HealthInput


CONSENT_VERSION = "screening-data-v1"


class AssessmentCreateRequest(BaseModel):
    """A patient submits model inputs only after explicitly accepting consent."""
    model_config = ConfigDict(extra="forbid")

    health_data: HealthInput
    consent_accepted: bool
    consent_version: str = Field(default=CONSENT_VERSION, min_length=1, max_length=40)
    chief_concern: str | None = Field(default=None, max_length=2000)
    symptoms: dict[str, Any] = Field(default_factory=dict)
    medical_history: dict[str, Any] = Field(default_factory=dict)
    family_history: dict[str, Any] = Field(default_factory=dict)
    medication_history: list[dict[str, Any]] = Field(default_factory=list)
