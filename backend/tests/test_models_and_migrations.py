from datetime import date
from decimal import Decimal

import pytest
from alembic import command
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password, utc_now
from app.db.session import get_engine, get_session_factory
from app.models import (
    Account,
    AccountType,
    AuditLog,
    Business,
    BusinessMember,
    BusinessRole,
    Customer,
    Document,
    DocumentEntityType,
    Expense,
    GSTRecord,
    GSTRecordType,
    Invoice,
    InvoiceItem,
    InvoiceStatus,
    JournalEntry,
    JournalEntryLine,
    JournalEntryStatus,
    Notification,
    Payment,
    PaymentDirection,
    PaymentMethod,
    Subscription,
    SubscriptionStatus,
    Transaction,
    TransactionType,
    User,
    Vendor,
)

EXPECTED_TABLES = {
    "users",
    "user_sessions",
    "password_reset_tokens",
    "businesses",
    "business_members",
    "customers",
    "vendors",
    "invoices",
    "invoice_items",
    "payments",
    "expenses",
    "transactions",
    "accounts",
    "journal_entries",
    "journal_entry_lines",
    "documents",
    "gst_records",
    "notifications",
    "subscriptions",
    "audit_logs",
}


def test_alembic_creates_all_expected_tables_and_downgrades(migrated_env) -> None:
    engine = get_engine()
    assert engine is not None
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    assert EXPECTED_TABLES.issubset(tables)

    # Confirm downgrade -> upgrade round-trip succeeds cleanly.
    command.downgrade(migrated_env["alembic_cfg"], "base")
    inspector_after_down = inspect(engine)
    assert EXPECTED_TABLES.isdisjoint(set(inspector_after_down.get_table_names()))

    command.upgrade(migrated_env["alembic_cfg"], "head")
    inspector_after_up = inspect(engine)
    assert EXPECTED_TABLES.issubset(set(inspector_after_up.get_table_names()))


def test_full_domain_persistence_and_decimal_precision(db_session: Session) -> None:
    now = utc_now()
    today = date.today()

    user = User(
        email="ledger@hisabflow.in",
        password_hash=hash_password("LedgerPass1"),
        full_name="Ledger Owner",
    )
    biz_1 = Business(name="Biz One", currency_code="INR", state_code="27")
    biz_2 = Business(name="Biz Two", currency_code="INR", state_code="29")
    db_session.add_all([user, biz_1, biz_2])
    db_session.flush()

    member = BusinessMember(business_id=biz_1.id, user_id=user.id, role=BusinessRole.OWNER)
    subscription = Subscription(
        business_id=biz_1.id,
        plan_code="pro",
        status=SubscriptionStatus.ACTIVE,
        starts_at=now,
    )
    customer_1 = Customer(business_id=biz_1.id, name="Client One", state_code="27")
    customer_2 = Customer(business_id=biz_2.id, name="Client Two", state_code="29")
    vendor = Vendor(business_id=biz_1.id, name="Cloud Vendor India")
    account_cash = Account(
        business_id=biz_1.id, code="1001", name="Bank Account", account_type=AccountType.ASSET
    )
    account_rev = Account(
        business_id=biz_1.id, code="4001", name="Service Revenue", account_type=AccountType.REVENUE
    )
    db_session.add_all([member, subscription, customer_1, customer_2, vendor, account_cash, account_rev])
    db_session.flush()

    # Exact decimal INR values (no binary float drift).
    inv_1 = Invoice(
        business_id=biz_1.id,
        customer_id=customer_1.id,
        created_by_user_id=user.id,
        invoice_number="HF-2026-001",
        status=InvoiceStatus.SENT,
        issue_date=today,
        subtotal=Decimal("10000.10"),
        cgst_amount=Decimal("900.01"),
        sgst_amount=Decimal("900.01"),
        tax_amount=Decimal("1800.02"),
        total_amount=Decimal("11800.12"),
    )
    # Same invoice number in a DIFFERENT business must be allowed.
    inv_2 = Invoice(
        business_id=biz_2.id,
        customer_id=customer_2.id,
        invoice_number="HF-2026-001",
        issue_date=today,
        subtotal=Decimal("500.00"),
        total_amount=Decimal("500.00"),
    )
    db_session.add_all([inv_1, inv_2])
    db_session.flush()

    item = InvoiceItem(
        business_id=biz_1.id,
        invoice_id=inv_1.id,
        description="UI/UX Retainer",
        quantity=Decimal("1.500"),
        unit_price=Decimal("6666.73"),
        tax_rate=Decimal("18.00"),
        tax_amount=Decimal("1800.02"),
        line_total=Decimal("11800.12"),
    )
    payment = Payment(
        business_id=biz_1.id,
        invoice_id=inv_1.id,
        customer_id=customer_1.id,
        recorded_by_user_id=user.id,
        direction=PaymentDirection.INCOMING,
        method=PaymentMethod.UPI,
        amount=Decimal("11800.12"),
        payment_date=today,
        reference_number="UPI-REF-001",
    )
    expense = Expense(
        business_id=biz_1.id,
        vendor_id=vendor.id,
        expense_date=today,
        category="Software",
        description="Hosting bill",
        amount=Decimal("2500.00"),
        tax_amount=Decimal("450.00"),
        total_amount=Decimal("2950.00"),
        is_itc_eligible=True,
    )
    db_session.add_all([item, payment, expense])
    db_session.flush()

    txn = Transaction(
        business_id=biz_1.id,
        account_id=account_cash.id,
        payment_id=payment.id,
        transaction_date=today,
        transaction_type=TransactionType.CREDIT,
        amount=Decimal("11800.12"),
        description="Invoice HF-2026-001 paid",
    )
    je = JournalEntry(
        business_id=biz_1.id,
        created_by_user_id=user.id,
        entry_number="JE-0001",
        entry_date=today,
        description="Record invoice revenue",
        status=JournalEntryStatus.POSTED,
        posted_at=now,
    )
    db_session.add_all([txn, je])
    db_session.flush()

    line_dr = JournalEntryLine(
        business_id=biz_1.id,
        journal_entry_id=je.id,
        account_id=account_cash.id,
        debit=Decimal("11800.12"),
        credit=Decimal("0.00"),
    )
    line_cr = JournalEntryLine(
        business_id=biz_1.id,
        journal_entry_id=je.id,
        account_id=account_rev.id,
        debit=Decimal("0.00"),
        credit=Decimal("11800.12"),
    )
    doc = Document(
        business_id=biz_1.id,
        uploaded_by_user_id=user.id,
        entity_type=DocumentEntityType.INVOICE,
        entity_id=inv_1.id,
        file_name="hf-2026-001.pdf",
        content_type="application/pdf",
        file_size_bytes=4096,
        storage_key="biz1/invoices/hf-2026-001.pdf",
    )
    gst = GSTRecord(
        business_id=biz_1.id,
        invoice_id=inv_1.id,
        record_type=GSTRecordType.OUTWARD_SUPPLY,
        filing_period="2026-12",
        record_date=today,
        taxable_value=Decimal("10000.10"),
        cgst_amount=Decimal("900.01"),
        sgst_amount=Decimal("900.01"),
    )
    notif = Notification(
        business_id=biz_1.id,
        user_id=user.id,
        title="Invoice Paid",
        message="HF-2026-001 has been paid.",
    )
    audit = AuditLog(
        business_id=biz_1.id,
        actor_user_id=user.id,
        action="invoice.paid",
        entity_type="invoice",
        entity_id=inv_1.id,
        details={"amount": "11800.12"},
        created_at=now,
    )
    db_session.add_all([line_dr, line_cr, doc, gst, notif, audit])
    db_session.commit()

    # Re-read using a brand-new session to confirm real DB persistence & exact Decimal types.
    factory = get_session_factory()
    assert factory is not None
    with factory() as verify_session:
        loaded = verify_session.get(Invoice, inv_1.id)
        assert loaded is not None
        assert isinstance(loaded.total_amount, Decimal)
        assert loaded.total_amount == Decimal("11800.12")
        assert loaded.subtotal + loaded.tax_amount == loaded.total_amount

    # Duplicate invoice number within the SAME business must fail.
    dup_inv = Invoice(
        business_id=biz_1.id,
        customer_id=customer_1.id,
        invoice_number="HF-2026-001",
        issue_date=today,
        total_amount=Decimal("100.00"),
    )
    db_session.add(dup_inv)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
