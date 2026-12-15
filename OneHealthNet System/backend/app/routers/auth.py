from datetime import datetime, timedelta, timezone
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from jwt import InvalidTokenError
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.dependencies import get_current_user, get_user_roles
from ..core.security import (
    DUMMY_PASSWORD_HASH, create_access_token, hash_password, hash_token, new_csrf_token,
    new_opaque_token, verify_password,
)
from ..db.models import (
    AuthSession, EmailVerificationToken, PatientProfile, PasswordResetToken,
    Role, User, UserRole, UserProfile, UserSetting, utcnow,
)
from ..db.session import get_db
from ..auth_schemas import (
    ActionResponse, AuthResponse, ForgotPasswordRequest, LoginRequest,
    RegisterRequest, ResetPasswordRequest, UserResponse, VerifyEmailRequest,
)
from ..services.audit import write_audit
from ..services.email import deliver_or_return_dev_link

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _set_auth_cookies(response: Response, refresh_token: str, csrf_token: str) -> None:
    settings = get_settings()
    common = {
        "secure": settings.COOKIE_SECURE,
        "samesite": settings.COOKIE_SAMESITE,
        "domain": settings.COOKIE_DOMAIN,
    }
    response.set_cookie(
        "ohn_refresh", refresh_token, max_age=settings.REFRESH_TOKEN_DAYS * 86400,
        httponly=True, path="/api/auth", **common,
    )
    response.set_cookie(
        "ohn_csrf", csrf_token, max_age=settings.REFRESH_TOKEN_DAYS * 86400,
        httponly=False, path="/", **common,
    )


def _clear_auth_cookies(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie("ohn_refresh", path="/api/auth", domain=settings.COOKIE_DOMAIN)
    response.delete_cookie("ohn_csrf", path="/", domain=settings.COOKIE_DOMAIN)


def _check_csrf(request: Request) -> None:
    cookie = request.cookies.get("ohn_csrf")
    header = request.headers.get("x-csrf-token")
    if not cookie or not header or not secrets.compare_digest(cookie, header):
        raise HTTPException(status_code=403, detail="Security check failed. Refresh the page and try again.")


def _user_response(db: Session, user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_email_verified=user.is_email_verified,
        roles=sorted(get_user_roles(db, user.id)),
    )


def _issue_session(db: Session, user: User, request: Request, response: Response) -> AuthResponse:
    settings = get_settings()
    refresh_token = new_opaque_token()
    csrf_token = new_csrf_token()
    auth_session = AuthSession(
        user_id=user.id,
        refresh_token_hash=hash_token(refresh_token),
        user_agent=request.headers.get("user-agent", "")[:500],
        ip_address=request.client.host if request.client else None,
        expires_at=utcnow() + timedelta(days=settings.REFRESH_TOKEN_DAYS),
    )
    db.add(auth_session)
    db.flush()
    user.last_login_at = utcnow()
    user.failed_login_count = 0
    user.locked_until = None
    write_audit(db, action="auth.login", resource_type="user", actor_user_id=user.id, resource_id=user.id, request=request)
    db.commit()
    _set_auth_cookies(response, refresh_token, csrf_token)
    return AuthResponse(
        access_token=create_access_token(user.id, auth_session.id),
        user=_user_response(db, user),
        csrf_token=csrf_token,
    )


@router.post("/register", response_model=ActionResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    email = str(payload.email).strip().lower()
    existing = db.scalar(select(User).where(User.email == email))
    if existing:
        # Generic response avoids confirming whether an address is registered.
        return ActionResponse(message="If this email can be registered, a verification message will be sent.")

    patient_role = db.scalar(select(Role).where(Role.name == "patient"))
    if not patient_role:
        raise HTTPException(status_code=503, detail="Account services are not initialized. Please try again later.")

    user = User(email=email, password_hash=hash_password(payload.password), full_name=payload.full_name)
    db.add(user)
    db.flush()
    db.add(UserRole(user_id=user.id, role_id=patient_role.id))
    db.add(UserProfile(user_id=user.id, preferred_language=payload.preferred_language))
    db.add(UserSetting(user_id=user.id, language=payload.preferred_language))
    db.add(PatientProfile(user_id=user.id, patient_number=f"OHN-{user.id[:8].upper()}"))

    raw_token = new_opaque_token()
    db.add(EmailVerificationToken(
        user_id=user.id,
        token_hash=hash_token(raw_token),
        expires_at=utcnow() + timedelta(hours=24),
    ))
    write_audit(db, action="auth.register", resource_type="user", actor_user_id=user.id, resource_id=user.id, request=request)
    db.commit()

    dev_link = None
    if settings.EMAIL_VERIFICATION_REQUIRED:
        try:
            dev_link = deliver_or_return_dev_link(
                email, "Verify your OneHealthNet account", "/verify-email", raw_token,
                f"Hello {payload.full_name},\n\nPlease verify your email address to activate your OneHealthNet account.",
            )
        except Exception:
            # Account exists but remains unverified. User can request another link.
            raise HTTPException(status_code=503, detail="Your account was created, but email delivery is unavailable. Please use resend verification after email service is restored.")
    else:
        user.is_email_verified = True
        db.commit()

    return ActionResponse(
        message="Account created. Check your email for a verification link before signing in.",
        development_link=dev_link,
    )


@router.post("/resend-verification", response_model=ActionResponse)
def resend_verification(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    email = str(payload.email).strip().lower()
    user = db.scalar(select(User).where(User.email == email, User.deleted_at.is_(None)))
    if not user or user.is_email_verified:
        return ActionResponse(message="If the account needs verification, a message will be sent.")
    raw_token = new_opaque_token()
    db.add(EmailVerificationToken(user_id=user.id, token_hash=hash_token(raw_token), expires_at=utcnow() + timedelta(hours=24)))
    db.commit()
    try:
        link = deliver_or_return_dev_link(email, "Verify your OneHealthNet account", "/verify-email", raw_token, "Please verify your OneHealthNet account.")
    except Exception:
        raise HTTPException(status_code=503, detail="Email delivery is temporarily unavailable.")
    return ActionResponse(message="If the account needs verification, a message will be sent.", development_link=link)


@router.post("/verify-email", response_model=ActionResponse)
def verify_email(payload: VerifyEmailRequest, db: Session = Depends(get_db)):
    now = utcnow()
    token_row = db.scalar(select(EmailVerificationToken).where(
        EmailVerificationToken.token_hash == hash_token(payload.token),
        EmailVerificationToken.used_at.is_(None),
        EmailVerificationToken.expires_at > now,
    ))
    if not token_row:
        raise HTTPException(status_code=400, detail="This verification link is invalid or expired.")
    user = db.get(User, token_row.user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=400, detail="This account cannot be verified.")
    token_row.used_at = now
    user.is_email_verified = True
    db.add(token_row)
    write_audit(db, action="auth.email_verified", resource_type="user", actor_user_id=user.id, resource_id=user.id)
    db.commit()
    return ActionResponse(message="Your email is verified. You can now sign in.")


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    email = str(payload.email).strip().lower()
    user = db.scalar(select(User).where(User.email == email, User.deleted_at.is_(None)))
    now = utcnow()
    if not user:
        # Do a dummy hash verification to reduce timing differences for unknown addresses.
        verify_password(payload.password, DUMMY_PASSWORD_HASH)
        raise HTTPException(status_code=401, detail="Email or password is incorrect.")

    lock_until = user.locked_until
    if lock_until and lock_until.tzinfo is None:
        lock_until = lock_until.replace(tzinfo=timezone.utc)
    if lock_until and lock_until > now:
        raise HTTPException(status_code=429, detail="Too many unsuccessful attempts. Please try again later.")

    if not verify_password(payload.password, user.password_hash):
        user.failed_login_count += 1
        if user.failed_login_count >= 5:
            user.locked_until = now + timedelta(minutes=15)
            user.failed_login_count = 0
        db.commit()
        raise HTTPException(status_code=401, detail="Email or password is incorrect.")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="This account is disabled. Contact support.")
    if get_settings().EMAIL_VERIFICATION_REQUIRED and not user.is_email_verified:
        raise HTTPException(status_code=403, detail="Please verify your email address before signing in.")
    return _issue_session(db, user, request, response)


@router.post("/refresh", response_model=AuthResponse)
def refresh_session(request: Request, response: Response, db: Session = Depends(get_db)):
    _check_csrf(request)
    raw_token = request.cookies.get("ohn_refresh")
    if not raw_token:
        raise HTTPException(status_code=401, detail="Your session has expired. Please sign in again.")
    session = db.scalar(
        select(AuthSession)
        .where(AuthSession.refresh_token_hash == hash_token(raw_token))
        .with_for_update()
    )
    now = utcnow()
    session_expiry = session.expires_at if session else None
    if session_expiry and session_expiry.tzinfo is None:
        session_expiry = session_expiry.replace(tzinfo=timezone.utc)
    if not session or session.revoked_at is not None or not session_expiry or session_expiry <= now:
        raise HTTPException(status_code=401, detail="Your session has expired. Please sign in again.")
    user = db.get(User, session.user_id)
    if not user or not user.is_active or user.deleted_at is not None:
        session.revoked_at = now
        db.commit()
        raise HTTPException(status_code=401, detail="This account is not available.")

    # Rotate the refresh token on every use; the previous token becomes unusable.
    session.revoked_at = now
    session.last_used_at = now
    settings = get_settings()
    new_refresh = new_opaque_token()
    new_csrf = new_csrf_token()
    new_session = AuthSession(
        user_id=user.id,
        refresh_token_hash=hash_token(new_refresh),
        user_agent=request.headers.get("user-agent", "")[:500],
        ip_address=request.client.host if request.client else None,
        expires_at=now + timedelta(days=settings.REFRESH_TOKEN_DAYS),
    )
    db.add(new_session)
    db.flush()
    db.commit()
    _set_auth_cookies(response, new_refresh, new_csrf)
    return AuthResponse(access_token=create_access_token(user.id, new_session.id), user=_user_response(db, user), csrf_token=new_csrf)


@router.post("/logout", response_model=ActionResponse)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    # Logout must work even when the short-lived access token has expired.
    _check_csrf(request)
    raw_token = request.cookies.get("ohn_refresh")
    actor_id = None
    if raw_token:
        session = db.scalar(select(AuthSession).where(AuthSession.refresh_token_hash == hash_token(raw_token)))
        if session and session.revoked_at is None:
            session.revoked_at = utcnow()
            actor_id = session.user_id
    if actor_id:
        write_audit(db, action="auth.logout", resource_type="user", actor_user_id=actor_id, resource_id=actor_id, request=request)
    db.commit()
    _clear_auth_cookies(response)
    return ActionResponse(message="You have been signed out.")


@router.post("/forgot-password", response_model=ActionResponse)
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    email = str(payload.email).strip().lower()
    user = db.scalar(select(User).where(User.email == email, User.is_active.is_(True), User.deleted_at.is_(None)))
    if not user:
        return ActionResponse(message="If an account exists for this email, password reset instructions will be sent.")
    raw_token = new_opaque_token()
    db.add(PasswordResetToken(user_id=user.id, token_hash=hash_token(raw_token), expires_at=utcnow() + timedelta(minutes=30)))
    db.commit()
    try:
        link = deliver_or_return_dev_link(email, "Reset your OneHealthNet password", "/reset-password", raw_token, "A password reset was requested for your account.")
    except Exception:
        raise HTTPException(status_code=503, detail="Email delivery is temporarily unavailable.")
    return ActionResponse(message="If an account exists for this email, password reset instructions will be sent.", development_link=link)


@router.post("/reset-password", response_model=ActionResponse)
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    now = utcnow()
    token_row = db.scalar(select(PasswordResetToken).where(
        PasswordResetToken.token_hash == hash_token(payload.token),
        PasswordResetToken.used_at.is_(None),
        PasswordResetToken.expires_at > now,
    ))
    if not token_row:
        raise HTTPException(status_code=400, detail="This password reset link is invalid or expired.")
    user = db.get(User, token_row.user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=400, detail="This account cannot reset its password.")
    user.password_hash = hash_password(payload.new_password)
    user.password_changed_at = now
    db.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
        .values(used_at=now)
    )
    db.execute(update(AuthSession).where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None)).values(revoked_at=now))
    db.commit()
    return ActionResponse(message="Your password has been reset. Please sign in with your new password.")


@router.get("/me", response_model=UserResponse)
def get_me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _user_response(db, user)
