from datetime import date
from decimal import Decimal
import re

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Invoice, Payment
from app.models.enums import InvoiceStatus, PaymentDirection
from app.services.invoicing import round_money

_RECEIPT_SEQ_RE = re.compile(r"^RCP-(\d{4})-(\d+)$")

PAYABLE_INVOICE_STATUSES: frozenset[InvoiceStatus] = frozenset(
    {
        InvoiceStatus.SENT,
        InvoiceStatus.PARTIALLY_PAID,
        InvoiceStatus.OVERDUE,
    }
)


def generate_next_receipt_number(
    db: Session, business_id: str, payment_date: date | None = None
) -> str:
    """Generate sequential receipt number scoped to a business: RCP-YYYY-0001."""
    year = (payment_date or date.today()).year
    prefix = f"RCP-{year}-"
    existing_numbers = db.scalars(
        select(Payment.receipt_number).where(
            Payment.business_id == business_id,
            Payment.receipt_number.like(f"{prefix}%"),
        )
    ).all()

    max_seq = 0
    for number in existing_numbers:
        if not number:
            continue
        match = _RECEIPT_SEQ_RE.match(number)
        if match and int(match.group(1)) == year:
            max_seq = max(max_seq, int(match.group(2)))

    return f"{prefix}{max_seq + 1:04d}"


def get_invoice_paid_total(db: Session, business_id: str, invoice_id: str) -> Decimal:
    """Sum all active (non-voided) incoming payments applied to an invoice."""
    total = db.scalar(
        select(func.coalesce(func.sum(Payment.amount), Decimal("0.00"))).where(
            Payment.business_id == business_id,
            Payment.invoice_id == invoice_id,
            Payment.direction == PaymentDirection.INCOMING,
            Payment.is_voided.is_(False),
        )
    )
    return round_money(Decimal(str(total or "0.00")))


def recalculate_invoice_payment_state(
    db: Session,
    invoice: Invoice,
    *,
    as_of_date: date | None = None,
) -> tuple[InvoiceStatus, InvoiceStatus, Decimal, Decimal]:
    """Recalculate invoice amount_paid and status strictly from persisted non-voided payments.

    Returns (old_status, new_status, new_paid, balance_due).
    """
    today = as_of_date or date.today()
    old_status = invoice.status
    paid_total = get_invoice_paid_total(db, invoice.business_id, invoice.id)
    invoice_total = round_money(Decimal(str(invoice.total_amount)))

    invoice.amount_paid = paid_total
    balance_due = max(Decimal("0.00"), round_money(invoice_total - paid_total))

    if invoice.status not in {InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED}:
        if balance_due == Decimal("0.00") and invoice_total > Decimal("0.00"):
            invoice.status = InvoiceStatus.PAID
        elif paid_total > Decimal("0.00"):
            invoice.status = InvoiceStatus.PARTIALLY_PAID
        elif invoice.due_date and invoice.due_date < today:
            invoice.status = InvoiceStatus.OVERDUE
        else:
            invoice.status = InvoiceStatus.SENT

    return old_status, invoice.status, paid_total, balance_due


def is_invoice_overdue(invoice: Invoice, *, as_of_date: date | None = None) -> bool:
    """Check whether an invoice has an unpaid balance past its due date."""
    today = as_of_date or date.today()
    if invoice.status in {InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED, InvoiceStatus.PAID}:
        return False
    balance = max(Decimal("0.00"), invoice.total_amount - invoice.amount_paid)
    if balance <= Decimal("0.00"):
        return False
    return invoice.status == InvoiceStatus.OVERDUE or bool(
        invoice.due_date and invoice.due_date < today
    )
