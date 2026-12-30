from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import InvoiceStatus


class InvoiceItemInputSchema(BaseModel):
    description: str = Field(..., min_length=1, max_length=300)
    hsn_sac_code: str | None = Field(default=None, max_length=16)
    quantity: Decimal = Field(..., gt=Decimal("0"))
    unit_price: Decimal = Field(..., ge=Decimal("0"))
    discount_amount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    tax_rate: Decimal = Field(default=Decimal("18.00"), ge=Decimal("0"), le=Decimal("28"))

    @field_validator("description", mode="before")
    @classmethod
    def strip_desc(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("hsn_sac_code", mode="before")
    @classmethod
    def strip_hsn(cls, value: object) -> object:
        if isinstance(value, str):
            s = value.strip()
            return s if s else None
        return value


class InvoiceCreateRequest(BaseModel):
    customer_id: str = Field(..., min_length=1, max_length=36)
    invoice_number: str | None = Field(default=None, max_length=64)
    issue_date: date
    due_date: date | None = None
    place_of_supply: str | None = Field(default=None, min_length=2, max_length=2)
    discount_amount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    notes: str | None = Field(default=None, max_length=1500)
    terms: str | None = Field(default=None, max_length=1000)
    status: InvoiceStatus = InvoiceStatus.DRAFT
    items: list[InvoiceItemInputSchema] = Field(..., min_length=1)

    @field_validator("invoice_number", "notes", "terms", mode="before")
    @classmethod
    def strip_optional(cls, value: object) -> object:
        if isinstance(value, str):
            s = value.strip()
            return s if s else None
        return value

    @field_validator("status")
    @classmethod
    def check_initial_status(cls, value: InvoiceStatus) -> InvoiceStatus:
        if value not in {InvoiceStatus.DRAFT, InvoiceStatus.SENT}:
            raise ValueError("New invoices can only be created with status 'draft' or 'sent'.")
        return value


class InvoiceUpdateRequest(BaseModel):
    customer_id: str | None = Field(default=None, min_length=1, max_length=36)
    invoice_number: str | None = Field(default=None, max_length=64)
    issue_date: date | None = None
    due_date: date | None = None
    place_of_supply: str | None = Field(default=None, min_length=2, max_length=2)
    discount_amount: Decimal | None = Field(default=None, ge=Decimal("0"))
    notes: str | None = Field(default=None, max_length=1500)
    terms: str | None = Field(default=None, max_length=1000)
    items: list[InvoiceItemInputSchema] | None = Field(default=None, min_length=1)


class InvoiceStatusUpdateRequest(BaseModel):
    status: InvoiceStatus


class InvoiceItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    description: str
    hsn_sac_code: str | None
    quantity: Decimal
    unit_price: Decimal
    discount_amount: Decimal
    tax_rate: Decimal
    tax_amount: Decimal
    line_total: Decimal


class InvoiceListItemResponse(BaseModel):
    id: str
    business_id: str
    customer_id: str
    customer_name: str
    customer_gstin: str | None
    invoice_number: str
    status: InvoiceStatus
    issue_date: date
    due_date: date | None
    currency_code: str
    subtotal: Decimal
    discount_amount: Decimal
    tax_amount: Decimal
    cgst_amount: Decimal
    sgst_amount: Decimal
    igst_amount: Decimal
    total_amount: Decimal
    amount_paid: Decimal
    balance_due: Decimal
    created_at: datetime


class InvoiceBusinessSnapshot(BaseModel):
    id: str
    name: str
    legal_name: str | None
    gstin: str | None
    state_code: str | None
    address: str | None
    city: str | None
    pincode: str | None
    email: str | None
    phone: str | None


class InvoiceCustomerSnapshot(BaseModel):
    id: str
    name: str
    company_name: str | None
    email: str | None
    phone: str | None
    gstin: str | None
    state_code: str | None
    billing_address: str | None


class InvoiceAuditEntry(BaseModel):
    id: str
    action: str
    details: dict[str, object] | None
    created_at: datetime


class InvoiceDetailResponse(InvoiceListItemResponse):
    place_of_supply: str | None
    is_inter_state: bool
    notes: str | None
    terms: str | None
    updated_at: datetime
    items: list[InvoiceItemResponse]
    customer: InvoiceCustomerSnapshot
    business: InvoiceBusinessSnapshot
    audit_history: list[InvoiceAuditEntry] = []


class NextInvoiceNumberResponse(BaseModel):
    invoice_number: str
