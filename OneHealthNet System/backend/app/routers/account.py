from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.dependencies import get_current_user
from ..core.security import hash_password, verify_password
from ..db.models import PatientProfile, User, UserProfile, UserSetting, utcnow
from ..db.session import get_db
from ..auth_schemas import (
    ChangePasswordRequest, ProfileResponse, ProfileUpdateRequest,
    SettingsResponse, SettingsUpdateRequest, ActionResponse,
)
from ..services.audit import write_audit

router = APIRouter(prefix="/api/account", tags=["Account"])


@router.get("/profile", response_model=ProfileResponse)
def get_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile = db.scalar(select(UserProfile).where(UserProfile.user_id == user.id))
    patient = db.scalar(select(PatientProfile).where(PatientProfile.user_id == user.id))
    return ProfileResponse(
        full_name=user.full_name,
        email=user.email,
        phone_number=user.phone_number,
        preferred_name=profile.preferred_name if profile else None,
        date_of_birth=profile.date_of_birth if profile else None,
        sex_at_birth=profile.sex_at_birth if profile else None,
        preferred_language=profile.preferred_language if profile else "en",
        country_code=profile.country_code if profile else "BD",
        district=profile.district if profile else None,
        upazila=profile.upazila if profile else None,
        address_line=profile.address_line if profile else None,
        emergency_contact_name=profile.emergency_contact_name if profile else None,
        emergency_contact_phone=profile.emergency_contact_phone if profile else None,
        patient_number=patient.patient_number if patient else None,
    )


@router.put("/profile", response_model=ProfileResponse)
def update_profile(payload: ProfileUpdateRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data = payload.model_dump(exclude_unset=True)
    if "full_name" in data:
        user.full_name = " ".join((data.pop("full_name") or "").split())
        if len(user.full_name) < 2:
            raise HTTPException(status_code=422, detail="Please enter a valid full name.")
    if "phone_number" in data:
        user.phone_number = data.pop("phone_number")
    profile = db.scalar(select(UserProfile).where(UserProfile.user_id == user.id))
    if profile is None:
        profile = UserProfile(user_id=user.id)
        db.add(profile)
    for key, value in data.items():
        setattr(profile, key, value)
    profile.updated_at = utcnow()
    if "preferred_language" in data:
        setting = db.scalar(select(UserSetting).where(UserSetting.user_id == user.id))
        if setting:
            setting.language = data["preferred_language"]
    write_audit(db, action="account.profile_updated", resource_type="user_profile", actor_user_id=user.id, resource_id=user.id)
    db.commit()
    db.refresh(user)
    return get_profile(user, db)


@router.get("/settings", response_model=SettingsResponse)
def get_settings(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    settings = db.scalar(select(UserSetting).where(UserSetting.user_id == user.id))
    if settings is None:
        settings = UserSetting(user_id=user.id)
        db.add(settings)
        db.commit()
        db.refresh(settings)
    return SettingsResponse(**{
        "language": settings.language,
        "timezone": settings.timezone,
        "theme": settings.theme,
        "email_notifications": settings.email_notifications,
        "sms_notifications": settings.sms_notifications,
        "appointment_reminders": settings.appointment_reminders,
        "product_updates": settings.product_updates,
    })


@router.put("/settings", response_model=SettingsResponse)
def update_settings(payload: SettingsUpdateRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    settings = db.scalar(select(UserSetting).where(UserSetting.user_id == user.id))
    if settings is None:
        settings = UserSetting(user_id=user.id)
        db.add(settings)
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(settings, key, value)
    if "language" in data:
        profile = db.scalar(select(UserProfile).where(UserProfile.user_id == user.id))
        if profile:
            profile.preferred_language = data["language"]
    write_audit(db, action="account.settings_updated", resource_type="user_settings", actor_user_id=user.id, resource_id=user.id)
    db.commit()
    db.refresh(settings)
    return SettingsResponse(**{
        "language": settings.language,
        "timezone": settings.timezone,
        "theme": settings.theme,
        "email_notifications": settings.email_notifications,
        "sms_notifications": settings.sms_notifications,
        "appointment_reminders": settings.appointment_reminders,
        "product_updates": settings.product_updates,
    })


@router.post("/change-password", response_model=ActionResponse)
def change_password(payload: ChangePasswordRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Your current password is incorrect.")
    if payload.current_password == payload.new_password:
        raise HTTPException(status_code=422, detail="Choose a new password different from your current password.")
    user.password_hash = hash_password(payload.new_password)
    user.password_changed_at = utcnow()
    # Existing refresh sessions are invalidated. The access token expires shortly.
    from sqlalchemy import update
    from ..db.models import AuthSession
    db.execute(update(AuthSession).where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None)).values(revoked_at=utcnow()))
    write_audit(db, action="account.password_changed", resource_type="user", actor_user_id=user.id, resource_id=user.id)
    db.commit()
    return ActionResponse(message="Password updated. Please sign in again on your devices.")
