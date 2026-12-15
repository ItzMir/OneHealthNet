from datetime import date, datetime
from pydantic import BaseModel, EmailStr, Field, ConfigDict, field_validator


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    preferred_language: str = Field(default="en", pattern="^(en|bn)$")

    @field_validator("full_name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("Please enter your full name.")
        return value


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=20, max_length=300)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=20, max_length=300)
    new_password: str = Field(min_length=12, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: EmailStr
    full_name: str
    is_email_verified: bool
    roles: list[str]


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse
    csrf_token: str
    message: str | None = None


class ActionResponse(BaseModel):
    message: str
    development_link: str | None = None


class ProfileResponse(BaseModel):
    full_name: str
    email: EmailStr
    phone_number: str | None = None
    preferred_name: str | None = None
    date_of_birth: date | None = None
    sex_at_birth: str | None = None
    preferred_language: str = "en"
    country_code: str = "BD"
    district: str | None = None
    upazila: str | None = None
    address_line: str | None = None
    emergency_contact_name: str | None = None
    emergency_contact_phone: str | None = None
    patient_number: str | None = None


class ProfileUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    phone_number: str | None = Field(default=None, max_length=30)
    preferred_name: str | None = Field(default=None, max_length=100)
    date_of_birth: date | None = None
    sex_at_birth: str | None = Field(default=None, pattern="^(female|male|intersex|unknown)$")
    preferred_language: str | None = Field(default=None, pattern="^(en|bn)$")
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    district: str | None = Field(default=None, max_length=100)
    upazila: str | None = Field(default=None, max_length=100)
    address_line: str | None = Field(default=None, max_length=300)
    emergency_contact_name: str | None = Field(default=None, max_length=120)
    emergency_contact_phone: str | None = Field(default=None, max_length=30)

    @field_validator("date_of_birth")
    @classmethod
    def validate_date_of_birth(cls, value: date | None) -> date | None:
        if value is not None and value > date.today():
            raise ValueError("Date of birth cannot be in the future.")
        return value


class SettingsResponse(BaseModel):
    language: str
    timezone: str
    theme: str
    email_notifications: bool
    sms_notifications: bool
    appointment_reminders: bool
    product_updates: bool


class SettingsUpdateRequest(BaseModel):
    language: str | None = Field(default=None, pattern="^(en|bn)$")
    timezone: str | None = Field(default=None, max_length=64)
    theme: str | None = Field(default=None, pattern="^(light|dark|system)$")
    email_notifications: bool | None = None
    sms_notifications: bool | None = None
    appointment_reminders: bool | None = None
    product_updates: bool | None = None
