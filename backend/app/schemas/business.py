from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models.enums import BusinessRole

GSTIN_MAX = 15


class BusinessCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=180)
    legal_name: str | None = Field(default=None, max_length=200)
    business_type: str | None = Field(default=None, max_length=80)
    gstin: str | None = Field(default=None, max_length=GSTIN_MAX)
    pan: str | None = Field(default=None, max_length=10)
    state_code: str | None = Field(default=None, min_length=2, max_length=2)
    currency_code: str = Field(default="INR", min_length=3, max_length=3)
    address: str | None = Field(default=None, max_length=500)
    city: str | None = Field(default=None, max_length=100)
    pincode: str | None = Field(default=None, max_length=12)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=30)

    @field_validator("name", mode="before")
    @classmethod
    def strip_name(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("gstin", "pan", "currency_code", mode="before")
    @classmethod
    def uppercase_codes(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip().upper()
            return stripped if stripped else None
        return value


class BusinessUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=180)
    legal_name: str | None = Field(default=None, max_length=200)
    business_type: str | None = Field(default=None, max_length=80)
    gstin: str | None = Field(default=None, max_length=GSTIN_MAX)
    pan: str | None = Field(default=None, max_length=10)
    state_code: str | None = Field(default=None, min_length=2, max_length=2)
    address: str | None = Field(default=None, max_length=500)
    city: str | None = Field(default=None, max_length=100)
    pincode: str | None = Field(default=None, max_length=12)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=30)

    @field_validator("gstin", "pan", mode="before")
    @classmethod
    def uppercase_codes(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip().upper()
            return stripped if stripped else None
        return value


class BusinessResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    legal_name: str | None
    business_type: str | None
    gstin: str | None
    pan: str | None
    state_code: str | None
    currency_code: str
    address: str | None
    city: str | None
    pincode: str | None
    email: str | None
    phone: str | None
    fiscal_year_start_month: int
    is_active: bool
    role: BusinessRole | None = None
    created_at: datetime


class AddMemberRequest(BaseModel):
    email: EmailStr
    role: BusinessRole = BusinessRole.MEMBER

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value


class BusinessMemberResponse(BaseModel):
    id: str
    business_id: str
    user_id: str
    email: EmailStr
    full_name: str
    role: BusinessRole
    is_active: bool
    created_at: datetime


class CustomerCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=180)
    company_name: str | None = Field(default=None, max_length=180)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=30)
    gstin: str | None = Field(default=None, max_length=GSTIN_MAX)
    state_code: str | None = Field(default=None, min_length=2, max_length=2)
    billing_address: str | None = Field(default=None, max_length=500)


class CustomerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    business_id: str
    name: str
    company_name: str | None
    email: str | None
    phone: str | None
    gstin: str | None
    state_code: str | None
    billing_address: str | None
    is_active: bool
    created_at: datetime


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    business_id: str | None
    actor_user_id: str | None
    action: str
    entity_type: str
    entity_id: str | None
    details: dict[str, object] | None
    created_at: datetime
