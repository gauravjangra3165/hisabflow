from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator

from app.models.enums import InvoiceStatus, PaymentDirection, PaymentMethod


class PaymentCreateRequest(BaseModel):
    invoice_id: str = Field(..., min_length=1, max_length=36)
    amount: Decimal = Field(..., gt=Decimal("0"))
    payment_date: date
    method: PaymentMethod = PaymentMethod.BANK_TRANSFER
    reference_number: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=1000)
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=128)

    @field_validator("reference_number", "notes", "idempotency_key", mode="before")
    @classmethod
    def strip_optional(cls, value: object) -> object:
        if isinstance(value, str):
            s = value.strip()
            return s if s else None
        return value


class VoidPaymentRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=300)

    @field_validator("reason", mode="before")
    @classmethod
    def strip_reason(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class PaymentResponse(BaseModel):
    id: str
    business_id: str
    receipt_number: str | None
    invoice_id: str | None
    invoice_number: str | None
    invoice_status: InvoiceStatus | None
    invoice_total: Decimal | None
    invoice_balance_due: Decimal | None
    customer_id: str | None
    customer_name: str | None
    direction: PaymentDirection
    method: PaymentMethod
    amount: Decimal
    currency_code: str
    payment_date: date
    reference_number: str | None
    notes: str | None
    is_voided: bool
    voided_at: datetime | None
    void_reason: str | None
    created_at: datetime


class OutstandingInvoiceItem(BaseModel):
    id: str
    invoice_number: str
    customer_id: str
    customer_name: str
    customer_phone: str | None
    status: InvoiceStatus
    issue_date: date
    due_date: date | None
    total_amount: Decimal
    amount_paid: Decimal
    balance_due: Decimal
    is_overdue: bool
    days_overdue: int = 0


class PaymentDashboardSummary(BaseModel):
    total_collected: Decimal
    total_outstanding: Decimal
    overdue_amount: Decimal
    overdue_count: int
    outstanding_count: int
    payment_count: int
    outstanding_invoices: list[OutstandingInvoiceItem]
    overdue_invoices: list[OutstandingInvoiceItem]


class CustomerStatementRow(BaseModel):
    entry_date: date
    entry_type: str  # "invoice" or "payment"
    reference: str
    description: str
    debit: Decimal
    credit: Decimal
    running_balance: Decimal


class CustomerStatementResponse(BaseModel):
    business_id: str
    customer_id: str
    customer_name: str
    customer_gstin: str | None
    from_date: date | None
    to_date: date | None
    total_invoiced: Decimal
    total_paid: Decimal
    outstanding_balance: Decimal
    rows: list[CustomerStatementRow]


class WhatsAppReminderResponse(BaseModel):
    invoice_id: str
    invoice_number: str
    customer_name: str
    phone_number: str | None
    balance_due: Decimal
    is_overdue: bool
    message: str
    whatsapp_url: str | None
    delivery_status: str
    disclaimer: str
