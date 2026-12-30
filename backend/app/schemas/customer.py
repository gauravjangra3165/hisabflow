import re
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models.enums import InvoiceStatus, PaymentDirection, PaymentMethod

_GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")


def normalize_gstin(value: object) -> object:
    if isinstance(value, str):
        stripped = value.strip().upper()
        if not stripped:
            return None
        if len(stripped) != 15 or not _GSTIN_RE.match(stripped):
            raise ValueError("GSTIN must be a valid 15-character Indian GST identification number.")
        return stripped
    return value


class CustomerCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=180)
    company_name: str | None = Field(default=None, max_length=180)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=30)
    gstin: str | None = Field(default=None, max_length=15)
    pan: str | None = Field(default=None, max_length=10)
    state_code: str | None = Field(default=None, min_length=2, max_length=2)
    billing_address: str | None = Field(default=None, max_length=600)
    shipping_address: str | None = Field(default=None, max_length=600)
    notes: str | None = Field(default=None, max_length=1000)

    @field_validator("name", mode="before")
    @classmethod
    def strip_name(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("company_name", "phone", "billing_address", "shipping_address", "notes", mode="before")
    @classmethod
    def strip_optional(cls, value: object) -> object:
        if isinstance(value, str):
            s = value.strip()
            return s if s else None
        return value

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: object) -> object:
        if isinstance(value, str):
            s = value.strip().lower()
            return s if s else None
        return value

    @field_validator("gstin", mode="before")
    @classmethod
    def check_gstin(cls, value: object) -> object:
        return normalize_gstin(value)

    @field_validator("pan", mode="before")
    @classmethod
    def check_pan(cls, value: object) -> object:
        if isinstance(value, str):
            s = value.strip().upper()
            return s if s else None
        return value


class CustomerUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=180)
    company_name: str | None = Field(default=None, max_length=180)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=30)
    gstin: str | None = Field(default=None, max_length=15)
    pan: str | None = Field(default=None, max_length=10)
    state_code: str | None = Field(default=None, min_length=2, max_length=2)
    billing_address: str | None = Field(default=None, max_length=600)
    shipping_address: str | None = Field(default=None, max_length=600)
    notes: str | None = Field(default=None, max_length=1000)

    @field_validator("gstin", mode="before")
    @classmethod
    def check_gstin(cls, value: object) -> object:
        return normalize_gstin(value)

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: object) -> object:
        if isinstance(value, str):
            s = value.strip().lower()
            return s if s else None
        return value


class CustomerSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    business_id: str
    name: str
    company_name: str | None
    email: str | None
    phone: str | None
    gstin: str | None
    pan: str | None
    state_code: str | None
    billing_address: str | None
    shipping_address: str | None
    notes: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime
    invoice_count: int = 0
    total_invoiced: Decimal = Decimal("0.00")
    total_paid: Decimal = Decimal("0.00")
    outstanding_balance: Decimal = Decimal("0.00")


class CustomerInvoiceHistoryItem(BaseModel):
    id: str
    invoice_number: str
    status: InvoiceStatus
    issue_date: date
    due_date: date | None
    total_amount: Decimal
    amount_paid: Decimal
    balance_due: Decimal


class CustomerPaymentHistoryItem(BaseModel):
    id: str
    invoice_id: str | None
    direction: PaymentDirection
    method: PaymentMethod
    amount: Decimal
    payment_date: date
    reference_number: str | None


class CustomerDetailResponse(CustomerSummaryResponse):
    invoices: list[CustomerInvoiceHistoryItem] = []
    payments: list[CustomerPaymentHistoryItem] = []
