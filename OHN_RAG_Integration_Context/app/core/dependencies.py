from datetime import datetime, timezone

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import AuthSession, Role, User, UserRole
from ..db.session import get_db
from .security import decode_access_token

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme), db: Session = Depends(get_db)) -> User:
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Your session is invalid or has expired. Please sign in again.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise credentials_error
    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.InvalidTokenError:
        raise credentials_error
    user = db.get(User, payload["sub"])
    session = db.get(AuthSession, payload["sid"])
    session_expiry = session.expires_at if session else None
    if session_expiry and session_expiry.tzinfo is None:
        session_expiry = session_expiry.replace(tzinfo=timezone.utc)
    if (not user or not user.is_active or user.deleted_at is not None
            or not session or session.user_id != user.id or session.revoked_at is not None
            or not session_expiry or session_expiry <= datetime.now(timezone.utc)):
        raise credentials_error
    return user


def get_user_roles(db: Session, user_id: str) -> set[str]:
    rows = db.execute(
        select(Role.name).join(UserRole, UserRole.role_id == Role.id).where(UserRole.user_id == user_id)
    ).all()
    return {row[0] for row in rows}


def require_roles(*allowed_roles: str):
    def dependency(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
        roles = get_user_roles(db, user.id)
        if not roles.intersection(allowed_roles):
            raise HTTPException(status_code=403, detail="You do not have permission to perform this action.")
        return user
    return dependency
