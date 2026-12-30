from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import AccountType, JournalEntryStatus


class AccountCreateRequest(BaseModel):
    code: str = Field(..., min_length=2, max_length=32)
    name: str = Field(..., min_length=2, max_length=150)
    account_type: AccountType
    description: str | None = Field(default=None, max_length=500)


class AccountBalanceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    code: str
    name: str
    account_type: AccountType
    description: str | None
    is_system: bool
    is_active: bool
    total_debit: Decimal = Decimal("0.00")
    total_credit: Decimal = Decimal("0.00")
    balance: Decimal = Decimal("0.00")  # Signed according to account's normal side


class JournalLineInputSchema(BaseModel):
    account_id: str = Field(..., min_length=1, max_length=36)
    debit: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    credit: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    description: str | None = Field(default=None, max_length=300)


class JournalEntryCreateRequest(BaseModel):
    entry_date: date
    description: str = Field(..., min_length=2, max_length=300)
    lines: list[JournalLineInputSchema] = Field(..., min_length=2)


class JournalEntryReverseRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=300)
    reversal_date: date | None = None


class JournalLineResponse(BaseModel):
    id: str
    account_id: str
    account_code: str
    account_name: str
    account_type: AccountType
    description: str | None
    debit: Decimal
    credit: Decimal


class JournalEntryResponse(BaseModel):
    id: str
    entry_number: str
    entry_date: date
    description: str
    status: JournalEntryStatus
    source_type: str | None
    source_id: str | None
    reverses_entry_id: str | None
    total_debit: Decimal
    total_credit: Decimal
    posted_at: datetime | None
    created_at: datetime
    lines: list[JournalLineResponse]


class GeneralLedgerRow(BaseModel):
    entry_id: str
    entry_number: str
    entry_date: date
    source_type: str | None
    account_code: str
    account_name: str
    account_type: AccountType
    description: str
    debit: Decimal
    credit: Decimal
    running_balance: Decimal


class PartyBalanceRow(BaseModel):
    party_id: str
    name: str
    gstin: str | None
    total_billed: Decimal
    total_settled: Decimal
    balance: Decimal


class FinancialSummaryResponse(BaseModel):
    from_date: date | None
    to_date: date | None
    revenue: Decimal
    cogs: Decimal
    gross_profit: Decimal
    operating_expenses: Decimal
    total_expenses: Decimal
    net_profit: Decimal
    monthly_expenses: Decimal
    trial_balance_debits: Decimal
    trial_balance_credits: Decimal
    is_balanced: bool
    account_balances: list[AccountBalanceResponse]


class LedgerRecordRow(BaseModel):
    record_id: str
    record_date: date
    reference: str
    party_name: str | None
    category_or_status: str
    amount: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    paid_or_balance: Decimal
