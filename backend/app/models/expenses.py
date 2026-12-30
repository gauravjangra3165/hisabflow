from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.base_mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import ExpenseStatus, PaymentMethod, TransactionType


class Expense(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "expenses"
    __table_args__ = (
        UniqueConstraint("business_id", "expense_number", name="uq_expenses_business_number"),
        Index("ix_expenses_business_date_category", "business_id", "expense_date", "category"),
        Index("ix_expenses_business_archived", "business_id", "is_archived"),
        CheckConstraint("amount >= 0", name="ck_expenses_amount_non_negative"),
        CheckConstraint("tax_amount >= 0", name="ck_expenses_tax_non_negative"),
        CheckConstraint("total_amount >= 0", name="ck_expenses_total_non_negative"),
    )

    business_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    vendor_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("vendors.id", ondelete="SET NULL"), nullable=True, index=True
    )
    recorded_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    expense_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    expense_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    paid_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(String(300), nullable=False)
    bill_number: Mapped[str | None] = mapped_column(String(80), nullable=True)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="INR", server_default="INR")
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    cgst_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"), server_default="0.00")
    sgst_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"), server_default="0.00")
    igst_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"), server_default="0.00")
    total_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    is_itc_eligible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    is_cogs: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    payment_method: Mapped[PaymentMethod | None] = mapped_column(
        SAEnum(PaymentMethod, native_enum=False, length=32), nullable=True
    )
    status: Mapped[ExpenseStatus] = mapped_column(
        SAEnum(ExpenseStatus, native_enum=False, length=32),
        nullable=False,
        default=ExpenseStatus.RECORDED,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    archive_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)


class Transaction(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "transactions"
    __table_args__ = (
        Index("ix_transactions_business_date", "business_id", "transaction_date"),
        CheckConstraint("amount > 0", name="ck_transactions_amount_positive"),
    )

    business_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    account_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    payment_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("payments.id", ondelete="SET NULL"), nullable=True, index=True
    )
    expense_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("expenses.id", ondelete="SET NULL"), nullable=True, index=True
    )
    transaction_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    transaction_type: Mapped[TransactionType] = mapped_column(
        SAEnum(TransactionType, native_enum=False, length=20), nullable=False
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="INR", server_default="INR")
    category: Mapped[str | None] = mapped_column(String(100), nullable=True)
    description: Mapped[str] = mapped_column(String(300), nullable=False)
    reference_number: Mapped[str | None] = mapped_column(String(120), nullable=True)
