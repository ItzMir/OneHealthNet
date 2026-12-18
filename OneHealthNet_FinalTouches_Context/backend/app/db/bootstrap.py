from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import DiseaseDefinition, Role
from ..diseases_meta import DISEASES, DISEASE_ORDER

DEFAULT_ROLES = {
    "patient": "A person receiving screening and patient-preparation services.",
    "chw": "A trained community health worker with assigned-patient access.",
    "clinician": "A qualified healthcare professional with assigned-patient access.",
    "organization_admin": "An administrator for an approved organization.",
    "platform_admin": "A restricted OneHealthNet platform administrator.",
}

LABEL_KINDS = {
    "cvd": "survey_history_signal",
    "liver_disease": "risk_proxy",
}


def ensure_system_roles(db: Session) -> None:
    for name, description in DEFAULT_ROLES.items():
        existing = db.scalar(select(Role).where(Role.name == name))
        if existing is None:
            db.add(Role(name=name, description=description))

    # Seed only disease catalogue metadata from the existing project's own metadata.
    # No clinical thresholds, test recommendations or treatment instructions are seeded here.
    for order, disease_key in enumerate(DISEASE_ORDER):
        existing = db.scalar(select(DiseaseDefinition).where(DiseaseDefinition.disease_key == disease_key))
        if existing is None:
            meta = DISEASES[disease_key]
            db.add(DiseaseDefinition(
                disease_key=disease_key,
                display_name=meta["name"],
                description=meta["short_description"],
                label_kind=LABEL_KINDS.get(disease_key, "screening_risk_estimate"),
                model_target_key=meta.get("label_key"),
                display_order=order,
                is_active=True,
            ))
    db.commit()
