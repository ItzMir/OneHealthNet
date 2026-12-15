from fastapi import Request
from sqlalchemy.orm import Session

from ..db.models import AuditLog


def write_audit(
    db: Session,
    *,
    action: str,
    resource_type: str,
    actor_user_id: str | None = None,
    resource_id: str | None = None,
    patient_id: str | None = None,
    request: Request | None = None,
    details: dict | None = None,
) -> None:
    client_ip = request.client.host if request and request.client else None
    user_agent = request.headers.get("user-agent", "")[:500] if request else None
    db.add(AuditLog(
        actor_user_id=actor_user_id,
        patient_id=patient_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        ip_address=client_ip,
        user_agent=user_agent,
        metadata_json=details or {},
    ))
