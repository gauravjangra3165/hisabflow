from dataclasses import dataclass
from datetime import date
from decimal import Decimal
import re
from urllib.parse import quote

from app.models import Business, Customer, Invoice
from app.services.invoicing import format_inr_plain

_DIGITS_RE = re.compile(r"\D+")


def normalize_whatsapp_phone(phone: str | None) -> str | None:
    """Normalize a phone string for wa.me links. Defaults 10-digit numbers to India (+91)."""
    if not phone:
        return None
    digits = _DIGITS_RE.sub("", phone)
    if len(digits) == 10:
        return f"91{digits}"
    if 11 <= len(digits) <= 15:
        return digits
    return None


@dataclass(frozen=True)
class WhatsAppReminder:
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


def build_whatsapp_reminder(
    *,
    business: Business,
    customer: Customer,
    invoice: Invoice,
    balance_due: Decimal,
    as_of_date: date | None = None,
) -> WhatsAppReminder:
    """Generate a polite click-to-WhatsApp payment reminder message and wa.me URL."""
    today = as_of_date or date.today()
    overdue = bool(invoice.due_date and invoice.due_date < today and balance_due > Decimal("0.00"))
    normalized_phone = normalize_whatsapp_phone(customer.phone)
    amount_str = format_inr_plain(balance_due)

    if balance_due <= Decimal("0.00"):
        message = (
            f"Hello {customer.name}, thank you! Invoice {invoice.invoice_number} "
            f"from {business.name} is fully paid (INR {format_inr_plain(invoice.total_amount)})."
        )
    elif overdue and invoice.due_date:
        days_overdue = (today - invoice.due_date).days
        message = (
            f"Hello {customer.name}, this is a gentle reminder from {business.name} that "
            f"invoice {invoice.invoice_number} for INR {amount_str} was due on "
            f"{invoice.due_date.isoformat()} ({days_overdue} day(s) overdue). "
            f"Please share the payment confirmation once completed. Thank you!"
        )
    elif invoice.due_date:
        message = (
            f"Hello {customer.name}, this is a friendly reminder from {business.name} regarding "
            f"invoice {invoice.invoice_number}. The pending balance is INR {amount_str}, "
            f"due on {invoice.due_date.isoformat()}. Thank you for your prompt attention!"
        )
    else:
        message = (
            f"Hello {customer.name}, this is a friendly reminder from {business.name} regarding "
            f"invoice {invoice.invoice_number}. The pending balance is INR {amount_str}. "
            f"Please let us know if you need any assistance. Thank you!"
        )

    whatsapp_url = (
        f"https://wa.me/{normalized_phone}?text={quote(message, safe='')}"
        if normalized_phone
        else None
    )

    return WhatsAppReminder(
        invoice_id=invoice.id,
        invoice_number=invoice.invoice_number,
        customer_name=customer.name,
        phone_number=normalized_phone,
        balance_due=balance_due,
        is_overdue=overdue,
        message=message,
        whatsapp_url=whatsapp_url,
        delivery_status="not_sent_link_only",
        disclaimer=(
            "This generates a click-to-WhatsApp link only. HisabFlow does not automatically send "
            "or confirm delivery of WhatsApp messages."
        ),
    )
