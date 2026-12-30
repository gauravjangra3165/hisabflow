from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Business, Customer, Invoice
from app.models.enums import InvoiceStatus

TWO_DP = Decimal("0.01")
THREE_DP = Decimal("0.001")
HUNDRED = Decimal("100")

ALLOWED_GST_RATES: frozenset[Decimal] = frozenset(
    {
        Decimal("0"),
        Decimal("0.25"),
        Decimal("3"),
        Decimal("5"),
        Decimal("12"),
        Decimal("18"),
        Decimal("28"),
    }
)

# Controlled invoice lifecycle state transitions.
# Finalized PAID and CANCELLED records cannot be modified or reopened.
ALLOWED_STATUS_TRANSITIONS: dict[InvoiceStatus, set[InvoiceStatus]] = {
    InvoiceStatus.DRAFT: {InvoiceStatus.SENT, InvoiceStatus.CANCELLED},
    InvoiceStatus.SENT: {
        InvoiceStatus.PARTIALLY_PAID,
        InvoiceStatus.PAID,
        InvoiceStatus.OVERDUE,
        InvoiceStatus.CANCELLED,
    },
    InvoiceStatus.PARTIALLY_PAID: {
        InvoiceStatus.PAID,
        InvoiceStatus.OVERDUE,
    },
    InvoiceStatus.OVERDUE: {
        InvoiceStatus.PARTIALLY_PAID,
        InvoiceStatus.PAID,
        InvoiceStatus.CANCELLED,
    },
    InvoiceStatus.PAID: set(),
    InvoiceStatus.CANCELLED: set(),
}

EDITABLE_INVOICE_STATUSES: frozenset[InvoiceStatus] = frozenset({InvoiceStatus.DRAFT})

_INVOICE_SEQ_RE = re.compile(r"^INV-(\d{4})-(\d+)$")


def round_money(value: Decimal) -> Decimal:
    return value.quantize(TWO_DP, rounding=ROUND_HALF_UP)


def round_qty(value: Decimal) -> Decimal:
    return value.quantize(THREE_DP, rounding=ROUND_HALF_UP)


def format_inr_plain(amount: Decimal) -> str:
    """Format Decimal as Indian-grouped string without Unicode glyph issues (e.g. '1,25,000.00')."""
    quantized = round_money(amount)
    sign = "-" if quantized < 0 else ""
    text = f"{abs(quantized):.2f}"
    integer_part, decimal_part = text.split(".")

    if len(integer_part) <= 3:
        grouped = integer_part
    else:
        last_three = integer_part[-3:]
        remaining = integer_part[:-3]
        chunks: list[str] = []
        while len(remaining) > 2:
            chunks.insert(0, remaining[-2:])
            remaining = remaining[:-2]
        if remaining:
            chunks.insert(0, remaining)
        grouped = ",".join(chunks + [last_three])

    return f"{sign}{grouped}.{decimal_part}"


@dataclass(frozen=True)
class LineItemInput:
    description: str
    quantity: Decimal
    unit_price: Decimal
    discount_amount: Decimal = Decimal("0.00")
    tax_rate: Decimal = Decimal("0.00")
    hsn_sac_code: str | None = None


@dataclass(frozen=True)
class CalculatedLineItem:
    description: str
    hsn_sac_code: str | None
    quantity: Decimal
    unit_price: Decimal
    gross_amount: Decimal
    discount_amount: Decimal
    taxable_amount: Decimal
    tax_rate: Decimal
    tax_amount: Decimal
    line_total: Decimal


@dataclass(frozen=True)
class CalculatedInvoiceTotals:
    items: list[CalculatedLineItem]
    subtotal: Decimal  # Sum of gross line amounts before discounts
    line_discount_total: Decimal
    invoice_discount_amount: Decimal
    discount_amount: Decimal  # line_discount_total + invoice_discount_amount
    taxable_amount: Decimal  # subtotal - discount_amount
    cgst_amount: Decimal
    sgst_amount: Decimal
    igst_amount: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    is_inter_state: bool
    place_of_supply: str | None


def resolve_place_of_supply(
    business: Business,
    customer: Customer,
    explicit_place_of_supply: str | None,
) -> tuple[str | None, bool]:
    """Determine effective place of supply state code and intra- vs inter-state GST mode."""
    pos: str | None = None
    if explicit_place_of_supply and explicit_place_of_supply.strip():
        pos = explicit_place_of_supply.strip()
    elif customer.state_code and customer.state_code.strip():
        pos = customer.state_code.strip()
    elif customer.gstin and len(customer.gstin.strip()) >= 2 and customer.gstin[:2].isdigit():
        pos = customer.gstin[:2]

    business_state = business.state_code.strip() if business.state_code else None
    if not business_state and business.gstin and len(business.gstin.strip()) >= 2 and business.gstin[:2].isdigit():
        business_state = business.gstin[:2]

    if business_state and pos:
        return pos, (business_state != pos)

    # Default to intra-state (CGST + SGST) when state codes are not yet specified.
    return pos, False


def calculate_invoice_totals(
    *,
    items: list[LineItemInput],
    invoice_discount: Decimal = Decimal("0.00"),
    is_inter_state: bool = False,
    place_of_supply: str | None = None,
) -> CalculatedInvoiceTotals:
    """Authoritative server-side Decimal calculation for GST invoices."""
    if not items:
        raise ValueError("An invoice must contain at least one line item.")

    invoice_discount_q = round_money(invoice_discount)
    if invoice_discount_q < Decimal("0.00"):
        raise ValueError("Invoice discount cannot be negative.")

    prepared: list[dict[str, object]] = []
    gross_subtotal = Decimal("0.00")
    line_discount_total = Decimal("0.00")
    net_before_invoice_discount = Decimal("0.00")

    for idx, item in enumerate(items, start=1):
        qty = round_qty(item.quantity)
        unit_price = round_money(item.unit_price)
        line_disc = round_money(item.discount_amount)
        tax_rate = item.tax_rate.quantize(TWO_DP, rounding=ROUND_HALF_UP)

        if qty <= Decimal("0.000"):
            raise ValueError(f"Line item {idx}: quantity must be greater than zero.")
        if unit_price < Decimal("0.00"):
            raise ValueError(f"Line item {idx}: unit price cannot be negative.")
        if line_disc < Decimal("0.00"):
            raise ValueError(f"Line item {idx}: discount cannot be negative.")
        if tax_rate.normalize() not in {r.normalize() for r in ALLOWED_GST_RATES}:
            allowed_str = ", ".join(str(r) for r in sorted(ALLOWED_GST_RATES))
            raise ValueError(f"Line item {idx}: GST rate {tax_rate}% is not valid. Allowed: {allowed_str}%.")

        gross = round_money(qty * unit_price)
        if line_disc > gross:
            raise ValueError(
                f"Line item {idx}: discount ({line_disc}) cannot exceed line amount ({gross})."
            )

        net_line = gross - line_disc
        gross_subtotal += gross
        line_discount_total += line_disc
        net_before_invoice_discount += net_line

        prepared.append(
            {
                "description": item.description.strip(),
                "hsn_sac_code": item.hsn_sac_code.strip() if item.hsn_sac_code else None,
                "quantity": qty,
                "unit_price": unit_price,
                "gross": gross,
                "line_disc": line_disc,
                "net_line": net_line,
                "tax_rate": tax_rate,
            }
        )

    if invoice_discount_q > net_before_invoice_discount:
        raise ValueError(
            f"Invoice discount ({invoice_discount_q}) cannot exceed taxable subtotal ({net_before_invoice_discount})."
        )

    # Distribute invoice-level discount proportionally across lines so line GST matches invoice GST.
    allocated_discounts: list[Decimal] = [Decimal("0.00")] * len(prepared)
    if invoice_discount_q > Decimal("0.00") and net_before_invoice_discount > Decimal("0.00"):
        positive_indices = [
            i for i, row in enumerate(prepared) if row["net_line"] > Decimal("0.00")  # type: ignore[operator]
        ]
        remaining_disc = invoice_discount_q
        for pos_idx, i in enumerate(positive_indices):
            net_line = prepared[i]["net_line"]  # type: ignore[assignment]
            if pos_idx == len(positive_indices) - 1:
                allocated_discounts[i] = remaining_disc
            else:
                share = round_money((net_line / net_before_invoice_discount) * invoice_discount_q)  # type: ignore[operator]
                share = min(share, net_line, remaining_disc)  # type: ignore[type-var]
                allocated_discounts[i] = share
                remaining_disc -= share

    calculated_items: list[CalculatedLineItem] = []
    total_taxable = Decimal("0.00")
    total_tax = Decimal("0.00")

    for i, row in enumerate(prepared):
        net_line: Decimal = row["net_line"]  # type: ignore[assignment]
        tax_rate: Decimal = row["tax_rate"]  # type: ignore[assignment]
        effective_taxable = net_line - allocated_discounts[i]
        line_tax = round_money(effective_taxable * tax_rate / HUNDRED)
        line_total = effective_taxable + line_tax

        total_taxable += effective_taxable
        total_tax += line_tax

        calculated_items.append(
            CalculatedLineItem(
                description=row["description"],  # type: ignore[arg-type]
                hsn_sac_code=row["hsn_sac_code"],  # type: ignore[arg-type]
                quantity=row["quantity"],  # type: ignore[arg-type]
                unit_price=row["unit_price"],  # type: ignore[arg-type]
                gross_amount=row["gross"],  # type: ignore[arg-type]
                discount_amount=row["line_disc"],  # type: ignore[arg-type]
                taxable_amount=effective_taxable,
                tax_rate=tax_rate,
                tax_amount=line_tax,
                line_total=line_total,
            )
        )

    if is_inter_state:
        igst_amount = total_tax
        cgst_amount = Decimal("0.00")
        sgst_amount = Decimal("0.00")
    else:
        cgst_amount = round_money(total_tax / Decimal("2"))
        sgst_amount = total_tax - cgst_amount
        igst_amount = Decimal("0.00")

    total_discount = line_discount_total + invoice_discount_q
    total_amount = round_money(gross_subtotal - total_discount + total_tax)

    return CalculatedInvoiceTotals(
        items=calculated_items,
        subtotal=round_money(gross_subtotal),
        line_discount_total=round_money(line_discount_total),
        invoice_discount_amount=invoice_discount_q,
        discount_amount=round_money(total_discount),
        taxable_amount=round_money(total_taxable),
        cgst_amount=cgst_amount,
        sgst_amount=sgst_amount,
        igst_amount=igst_amount,
        tax_amount=round_money(total_tax),
        total_amount=total_amount,
        is_inter_state=is_inter_state,
        place_of_supply=place_of_supply,
    )


def generate_next_invoice_number(db: Session, business_id: str, issue_date: date | None = None) -> str:
    """Generate next sequential invoice number scoped to a business: INV-YYYY-0001."""
    year = (issue_date or date.today()).year
    prefix = f"INV-{year}-"
    existing_numbers = db.scalars(
        select(Invoice.invoice_number).where(
            Invoice.business_id == business_id,
            Invoice.invoice_number.like(f"{prefix}%"),
        )
    ).all()

    max_seq = 0
    for number in existing_numbers:
        match = _INVOICE_SEQ_RE.match(number)
        if match and int(match.group(1)) == year:
            max_seq = max(max_seq, int(match.group(2)))

    return f"{prefix}{max_seq + 1:04d}"
