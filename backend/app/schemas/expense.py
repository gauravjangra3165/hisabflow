from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models.enums import ExpenseStatus, PaymentMethod
from app.schemas.customer import normalize_gstin


class VendorCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=180)
    company_name: str | None = Field(default=None, max_length=180)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=30)
    gstin: str | None = Field(default=None, max_length=15)
    state_code: str | None = Field(default=None, min_length=2, max_length=2)
    address: str | None = Field(default=None, max_length=600)
    notes: str | None = Field(default=None, max_length=1000)

    @field_validator("name", mode="before")
    @classmethod
    def strip_name(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("gstin", mode="before")
    @classmethod
    def check_gstin(cls, value: object) -> object:
        return normalize_gstin(value)

    @field_validator("email", mode="before")
    @classmethod
    def clean_email(cls, value: object) -> object:
        if isinstance(value, str):
            s = value.strip().lower()
            return s if s else None
        return value


class VendorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    business_id: str
    name: str
    company_name: str | None
    email: str | None
    phone: str | None
    gstin: str | None
    state_code: str | None
    address: str | None
    notes: str | None
    is_active: bool
    created_at: datetime
    expense_count: int = 0
    total_billed: Decimal = Decimal("0.00")
    total_paid: Decimal = Decimal("0.00")
    outstanding_balance: Decimal = Decimal("0.00")


class ExpenseReceiptInfo(BaseModel):
    id: str
    file_name: str
    content_type: str
    file_size_bytes: int
    created_at: datetime


class ExpenseCreateRequest(BaseModel):
    expense_date: date
    category: str = Field(..., min_length=2, max_length=100)
    description: str = Field(..., min_length=2, max_length=300)
    vendor_id: str | None = Field(default=None, max_length=36)
    bill_number: str | None = Field(default=None, max_length=80)
    amount: Decimal = Field(..., ge=Decimal("0"))
    tax_rate: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"), le=Decimal("28"))
    is_inter_state: bool = False
    is_itc_eligible: bool = False
    is_cogs: bool = False
    payment_method: PaymentMethod | None = PaymentMethod.BANK_TRANSFER
    status: ExpenseStatus = ExpenseStatus.RECORDED
    paid_at: date | None = None
    notes: str | None = Field(default=None, max_length=1500)

    @field_validator("category", "description", mode="before")
    @classmethod
    def strip_required(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("vendor_id", "bill_number", "notes", mode="before")
    @classmethod
    def strip_optional(cls, value: object) -> object:
        if isinstance(value, str):
            s = value.strip()
            return s if s else None
        return value

    @field_validator("status")
    @classmethod
    def check_status(cls, value: ExpenseStatus) -> ExpenseStatus:
        if value not in {ExpenseStatus.DRAFT, ExpenseStatus.RECORDED, ExpenseStatus.APPROVED, ExpenseStatus.PAID}:
            raise ValueError("Invalid initial expense status.")
        return value


class ExpenseUpdateRequest(BaseModel):
    expense_date: date | None = None
    category: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = Field(default=None, min_length=2, max_length=300)
    vendor_id: str | None = Field(default=None, max_length=36)
    bill_number: str | None = Field(default=None, max_length=80)
    amount: Decimal | None = Field(default=None, ge=Decimal("0"))
    tax_rate: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("28"))
    is_inter_state: bool | None = None
    is_itc_eligible: bool | None = None
    is_cogs: bool | None = None
    payment_method: PaymentMethod | None = None
    notes: str | None = Field(default=None, max_length=1500)
    correction_reason: str = Field(default="Expense updated", min_length=2, max_length=300)


class ExpenseArchiveRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=300)


class ExpenseMarkPaidRequest(BaseModel):
    paid_at: date
    payment_method: PaymentMethod = PaymentMethod.BANK_TRANSFER


class ExpenseResponse(BaseModel):
    id: str
    business_id: str
    expense_number: str | None
    vendor_id: str | None
    vendor_name: str | None
    expense_date: date
    paid_at: date | None
    category: str
    description: str
    bill_number: str | None
    currency_code: str
    amount: Decimal
    tax_amount: Decimal
    cgst_amount: Decimal
    sgst_amount: Decimal
    igst_amount: Decimal
    total_amount: Decimal
    is_itc_eligible: bool
    is_cogs: bool
    payment_method: PaymentMethod | None
    status: ExpenseStatus
    notes: str | None
    is_archived: bool
    archived_at: datetime | None
    archive_reason: str | None
    receipts: list[ExpenseReceiptInfo] = []
    created_at: datetime
    updated_at: datetime


class CategoryExpenseTotal(BaseModel):
    category: str
    count: int
    base_amount: Decimal
    tax_amount: Decimal
    total_amount: Decimal


class MonthlyExpenseTotal(BaseModel):
    month: str  # YYYY-MM
    count: int
    base_amount: Decimal
    tax_amount: Decimal
    total_amount: Decimal


class ExpenseReportResponse(BaseModel):
    total_expenses: Decimal
    total_tax: Decimal
    total_itc_eligible: Decimal
    unpaid_expenses: Decimal
    paid_expenses: Decimal
    expense_count: int
    categories: list[str]
    by_category: list[CategoryExpenseTotal]
    by_month: list[MonthlyExpenseTotal]
