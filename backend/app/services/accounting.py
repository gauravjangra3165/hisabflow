from dataclasses import dataclass
from datetime import date
from decimal import Decimal
import re
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.security import utc_now
from app.models import (
    Account,
    Expense,
    Invoice,
    JournalEntry,
    JournalEntryLine,
    Payment,
)
from app.models.enums import AccountType, JournalEntryStatus, PaymentMethod
from app.services.invoicing import round_money

_JE_SEQ_RE = re.compile(r"^JE-(\d{4})-(\d+)$")
_EXP_SEQ_RE = re.compile(r"^EXP-(\d{4})-(\d+)$")

# Standard Indian SMB double-entry Chart of Accounts
DEFAULT_ACCOUNTS: list[tuple[str, str, AccountType, str]] = [
    ("1000", "Cash on Hand", AccountType.ASSET, "Physical cash receipts and payments"),
    ("1010", "Bank Account", AccountType.ASSET, "Primary bank account (UPI, NEFT, RTGS, IMPS, Card)"),
    ("1100", "Accounts Receivable", AccountType.ASSET, "Amounts owed by customers on issued invoices"),
    ("1200", "Input GST Receivable (CGST)", AccountType.ASSET, "Eligible CGST input tax credit on purchases"),
    ("1210", "Input GST Receivable (SGST)", AccountType.ASSET, "Eligible SGST input tax credit on purchases"),
    ("1220", "Input GST Receivable (IGST)", AccountType.ASSET, "Eligible IGST input tax credit on purchases"),
    ("2000", "Accounts Payable", AccountType.LIABILITY, "Amounts owed to vendors and suppliers"),
    ("2100", "Output GST Payable (CGST)", AccountType.LIABILITY, "CGST collected on outward taxable supplies"),
    ("2110", "Output GST Payable (SGST)", AccountType.LIABILITY, "SGST collected on outward taxable supplies"),
    ("2120", "Output GST Payable (IGST)", AccountType.LIABILITY, "IGST collected on outward taxable supplies"),
    ("3000", "Owner's Equity / Capital", AccountType.EQUITY, "Owner capital and retained earnings"),
    ("4000", "Sales & Service Revenue", AccountType.REVENUE, "Income from issued invoices before GST"),
    ("4900", "Other Income", AccountType.REVENUE, "Miscellaneous non-operating income"),
    ("5000", "Cost of Goods Sold", AccountType.EXPENSE, "Direct delivery and project costs"),
    ("5100", "Software & Subscriptions", AccountType.EXPENSE, "SaaS tools, hosting, and cloud infrastructure"),
    ("5200", "Office & Rent", AccountType.EXPENSE, "Workspace rent, supplies, and maintenance"),
    ("5300", "Marketing & Advertising", AccountType.EXPENSE, "Ads, branding, and promotional spend"),
    ("5400", "Travel & Meals", AccountType.EXPENSE, "Business travel, accommodation, and client meals"),
    ("5500", "Professional & Legal Fees", AccountType.EXPENSE, "CA, legal, consulting, and compliance fees"),
    ("5600", "Utilities & Internet", AccountType.EXPENSE, "Electricity, broadband, and telecom bills"),
    ("5700", "Salaries & Contractors", AccountType.EXPENSE, "Payroll and freelancer payouts"),
    ("5900", "General Operating Expenses", AccountType.EXPENSE, "Other recurring business expenses"),
]

EXPENSE_CATEGORY_TO_ACCOUNT_CODE: dict[str, str] = {
    "cost of goods sold": "5000",
    "cogs": "5000",
    "direct cost": "5000",
    "software": "5100",
    "software & subscriptions": "5100",
    "hosting": "5100",
    "cloud": "5100",
    "office & rent": "5200",
    "rent": "5200",
    "office supplies": "5200",
    "marketing": "5300",
    "marketing & advertising": "5300",
    "advertising": "5300",
    "travel": "5400",
    "travel & meals": "5400",
    "meals": "5400",
    "professional fees": "5500",
    "professional & legal fees": "5500",
    "legal": "5500",
    "utilities": "5600",
    "utilities & internet": "5600",
    "internet": "5600",
    "salaries": "5700",
    "salaries & contractors": "5700",
    "contractors": "5700",
    "payroll": "5700",
}

EXPENSE_CATEGORIES: list[str] = [
    "Cost of Goods Sold",
    "Software & Subscriptions",
    "Office & Rent",
    "Marketing & Advertising",
    "Travel & Meals",
    "Professional & Legal Fees",
    "Utilities & Internet",
    "Salaries & Contractors",
    "General Operating Expenses",
]

# Debit-normal vs credit-normal accounting convention
DEBIT_NORMAL_TYPES = frozenset({AccountType.ASSET, AccountType.EXPENSE})


@dataclass(frozen=True)
class JournalLineDraft:
    account_id: str
    debit: Decimal = Decimal("0.00")
    credit: Decimal = Decimal("0.00")
    description: str | None = None


def ensure_default_accounts(db: Session, business_id: str) -> dict[str, Account]:
    """Idempotently seed standard Chart of Accounts for a business and return code -> Account."""
    existing = db.scalars(
        select(Account).where(Account.business_id == business_id)
    ).all()
    by_code = {acct.code: acct for acct in existing}

    created_any = False
    for code, name, acct_type, desc in DEFAULT_ACCOUNTS:
        if code not in by_code:
            acct = Account(
                business_id=business_id,
                code=code,
                name=name,
                account_type=acct_type,
                description=desc,
                is_system=True,
                is_active=True,
            )
            db.add(acct)
            by_code[code] = acct
            created_any = True

    if created_any:
        db.flush()

    return by_code


def map_expense_account(
    accounts: dict[str, Account], *, category: str, is_cogs: bool
) -> Account:
    if is_cogs:
        return accounts["5000"]
    code = EXPENSE_CATEGORY_TO_ACCOUNT_CODE.get(category.strip().lower(), "5900")
    return accounts.get(code, accounts["5900"])


def map_settlement_account(
    accounts: dict[str, Account], payment_method: PaymentMethod | None
) -> Account:
    if payment_method == PaymentMethod.CASH:
        return accounts["1000"]
    return accounts["1010"]


def generate_next_journal_number(
    db: Session, business_id: str, entry_date: date | None = None
) -> str:
    year = (entry_date or date.today()).year
    prefix = f"JE-{year}-"
    existing_numbers = db.scalars(
        select(JournalEntry.entry_number).where(
            JournalEntry.business_id == business_id,
            JournalEntry.entry_number.like(f"{prefix}%"),
        )
    ).all()
    max_seq = 0
    for number in existing_numbers:
        match = _JE_SEQ_RE.match(number)
        if match and int(match.group(1)) == year:
            max_seq = max(max_seq, int(match.group(2)))
    return f"{prefix}{max_seq + 1:04d}"


def generate_next_expense_number(
    db: Session, business_id: str, expense_date: date | None = None
) -> str:
    year = (expense_date or date.today()).year
    prefix = f"EXP-{year}-"
    existing_numbers = db.scalars(
        select(Expense.expense_number).where(
            Expense.business_id == business_id,
            Expense.expense_number.like(f"{prefix}%"),
        )
    ).all()
    max_seq = 0
    for number in existing_numbers:
        if not number:
            continue
        match = _EXP_SEQ_RE.match(number)
        if match and int(match.group(1)) == year:
            max_seq = max(max_seq, int(match.group(2)))
    return f"{prefix}{max_seq + 1:04d}"


def create_posted_journal_entry(
    db: Session,
    *,
    business_id: str,
    entry_date: date,
    description: str,
    lines: list[JournalLineDraft],
    created_by_user_id: str | None = None,
    source_type: str | None = None,
    source_id: str | None = None,
    idempotency_key: str | None = None,
    reverses_entry_id: str | None = None,
) -> JournalEntry:
    """Create a strictly balanced, posted double-entry JournalEntry.

    If idempotency_key already exists for the business, returns the existing entry without duplicating.
    """
    if idempotency_key:
        existing = db.scalar(
            select(JournalEntry)
            .options(selectinload(JournalEntry.lines))
            .where(
                JournalEntry.business_id == business_id,
                JournalEntry.idempotency_key == idempotency_key,
            )
        )
        if existing is not None:
            return existing

    if len(lines) < 2:
        raise ValueError("A journal entry must contain at least two lines.")

    total_debit = Decimal("0.00")
    total_credit = Decimal("0.00")
    normalized_lines: list[JournalLineDraft] = []
    account_ids: set[str] = set()

    for idx, line in enumerate(lines, start=1):
        dr = round_money(Decimal(str(line.debit)))
        cr = round_money(Decimal(str(line.credit)))
        if dr < Decimal("0.00") or cr < Decimal("0.00"):
            raise ValueError(f"Journal line {idx}: debit and credit cannot be negative.")
        if dr > Decimal("0.00") and cr > Decimal("0.00"):
            raise ValueError(f"Journal line {idx}: cannot have both debit and credit on the same line.")
        if dr == Decimal("0.00") and cr == Decimal("0.00"):
            continue
        total_debit += dr
        total_credit += cr
        account_ids.add(line.account_id)
        normalized_lines.append(
            JournalLineDraft(
                account_id=line.account_id,
                debit=dr,
                credit=cr,
                description=line.description,
            )
        )

    if len(normalized_lines) < 2:
        raise ValueError("A journal entry must contain at least two non-zero lines.")

    if total_debit <= Decimal("0.00"):
        raise ValueError("Total journal entry amount must be greater than zero.")

    if total_debit != total_credit:
        raise ValueError(
            f"Unbalanced journal entry: total debits (INR {total_debit:.2f}) "
            f"must equal total credits (INR {total_credit:.2f})."
        )

    # Verify all referenced accounts belong strictly to this business
    valid_count = db.scalar(
        select(func.count(Account.id)).where(
            Account.business_id == business_id,
            Account.id.in_(list(account_ids)),
        )
    )
    if int(valid_count or 0) != len(account_ids):
        raise ValueError("One or more accounts do not belong to this business.")

    entry = JournalEntry(
        business_id=business_id,
        created_by_user_id=created_by_user_id,
        reverses_entry_id=reverses_entry_id,
        entry_number=generate_next_journal_number(db, business_id, entry_date),
        idempotency_key=idempotency_key,
        entry_date=entry_date,
        description=description[:300],
        status=JournalEntryStatus.POSTED,
        source_type=source_type,
        source_id=source_id,
        posted_at=utc_now(),
    )
    db.add(entry)
    db.flush()

    for line in normalized_lines:
        db.add(
            JournalEntryLine(
                business_id=business_id,
                journal_entry_id=entry.id,
                account_id=line.account_id,
                description=(line.description or description)[:300],
                debit=line.debit,
                credit=line.credit,
            )
        )

    db.flush()
    return entry


def reverse_journal_entry(
    db: Session,
    *,
    original_entry: JournalEntry,
    reversal_date: date,
    reason: str,
    created_by_user_id: str | None = None,
    idempotency_key: str | None = None,
) -> JournalEntry:
    """Create a balanced reversing journal entry swapping debits and credits of original_entry."""
    already_reversed = db.scalar(
        select(JournalEntry).where(
            JournalEntry.business_id == original_entry.business_id,
            JournalEntry.reverses_entry_id == original_entry.id,
        )
    )
    if already_reversed is not None:
        return already_reversed

    lines = db.scalars(
        select(JournalEntryLine).where(
            JournalEntryLine.journal_entry_id == original_entry.id,
            JournalEntryLine.business_id == original_entry.business_id,
        )
    ).all()
    if not lines:
        raise ValueError("Original journal entry has no lines to reverse.")

    swapped = [
        JournalLineDraft(
            account_id=line.account_id,
            debit=line.credit,
            credit=line.debit,
            description=f"Reversal: {line.description or original_entry.description}",
        )
        for line in lines
    ]
    rev_entry = create_posted_journal_entry(
        db,
        business_id=original_entry.business_id,
        entry_date=reversal_date,
        description=f"Reversal of {original_entry.entry_number} — {reason}",
        lines=swapped,
        created_by_user_id=created_by_user_id,
        source_type="reversal",
        source_id=original_entry.source_id or original_entry.id,
        idempotency_key=idempotency_key or f"reverse:{original_entry.id}",
        reverses_entry_id=original_entry.id,
    )
    original_entry.status = JournalEntryStatus.VOIDED
    db.flush()
    return rev_entry


def _find_active_entries_for_source(
    db: Session, *, business_id: str, source_type: str, source_id: str
) -> list[JournalEntry]:
    return list(
        db.scalars(
            select(JournalEntry).where(
                JournalEntry.business_id == business_id,
                JournalEntry.source_type == source_type,
                JournalEntry.source_id == source_id,
                JournalEntry.status == JournalEntryStatus.POSTED,
            )
        ).all()
    )


def post_invoice_finalization(
    db: Session, *, invoice: Invoice, actor_user_id: str | None = None
) -> JournalEntry | None:
    """Post balanced AR/Revenue/Output-GST entry when an invoice is finalized (sent)."""
    if invoice.total_amount <= Decimal("0.00"):
        return None

    accounts = ensure_default_accounts(db, invoice.business_id)
    taxable = round_money(max(Decimal("0.00"), invoice.subtotal - invoice.discount_amount))
    cgst = round_money(invoice.cgst_amount)
    sgst = round_money(invoice.sgst_amount)
    igst = round_money(invoice.igst_amount)
    total = round_money(taxable + cgst + sgst + igst)

    lines: list[JournalLineDraft] = [
        JournalLineDraft(
            account_id=accounts["1100"].id,
            debit=total,
            description=f"Accounts Receivable — {invoice.invoice_number}",
        ),
        JournalLineDraft(
            account_id=accounts["4000"].id,
            credit=taxable,
            description=f"Sales Revenue — {invoice.invoice_number}",
        ),
    ]
    if cgst > Decimal("0.00"):
        lines.append(
            JournalLineDraft(
                account_id=accounts["2100"].id,
                credit=cgst,
                description=f"Output CGST — {invoice.invoice_number}",
            )
        )
    if sgst > Decimal("0.00"):
        lines.append(
            JournalLineDraft(
                account_id=accounts["2110"].id,
                credit=sgst,
                description=f"Output SGST — {invoice.invoice_number}",
            )
        )
    if igst > Decimal("0.00"):
        lines.append(
            JournalLineDraft(
                account_id=accounts["2120"].id,
                credit=igst,
                description=f"Output IGST — {invoice.invoice_number}",
            )
        )

    return create_posted_journal_entry(
        db,
        business_id=invoice.business_id,
        entry_date=invoice.issue_date,
        description=f"Invoice {invoice.invoice_number} finalized",
        lines=lines,
        created_by_user_id=actor_user_id,
        source_type="invoice",
        source_id=invoice.id,
        idempotency_key=f"invoice_finalize:{invoice.id}",
    )


def reverse_invoice_entries(
    db: Session, *, invoice: Invoice, reason: str, actor_user_id: str | None = None
) -> list[JournalEntry]:
    entries = _find_active_entries_for_source(
        db, business_id=invoice.business_id, source_type="invoice", source_id=invoice.id
    )
    reversals: list[JournalEntry] = []
    for entry in entries:
        reversals.append(
            reverse_journal_entry(
                db,
                original_entry=entry,
                reversal_date=date.today(),
                reason=reason,
                created_by_user_id=actor_user_id,
                idempotency_key=f"invoice_cancel:{invoice.id}:{entry.id}",
            )
        )
    return reversals


def post_payment_receipt(
    db: Session,
    *,
    payment: Payment,
    invoice: Invoice | None = None,
    actor_user_id: str | None = None,
) -> JournalEntry:
    """Post balanced Cash/Bank vs Accounts Receivable entry for an incoming payment."""
    accounts = ensure_default_accounts(db, payment.business_id)
    settle_acct = map_settlement_account(accounts, payment.method)
    label = payment.receipt_number or payment.id[:8]
    inv_label = f" for {invoice.invoice_number}" if invoice else ""

    return create_posted_journal_entry(
        db,
        business_id=payment.business_id,
        entry_date=payment.payment_date,
        description=f"Payment {label} received{inv_label}",
        lines=[
            JournalLineDraft(
                account_id=settle_acct.id,
                debit=round_money(payment.amount),
                description=f"Payment {label} ({payment.method.value})",
            ),
            JournalLineDraft(
                account_id=accounts["1100"].id,
                credit=round_money(payment.amount),
                description=f"AR settled — {label}{inv_label}",
            ),
        ],
        created_by_user_id=actor_user_id,
        source_type="payment",
        source_id=payment.id,
        idempotency_key=f"payment_receipt:{payment.id}",
    )


def reverse_payment_entries(
    db: Session, *, payment: Payment, reason: str, actor_user_id: str | None = None
) -> list[JournalEntry]:
    entries = _find_active_entries_for_source(
        db, business_id=payment.business_id, source_type="payment", source_id=payment.id
    )
    reversals: list[JournalEntry] = []
    for entry in entries:
        reversals.append(
            reverse_journal_entry(
                db,
                original_entry=entry,
                reversal_date=date.today(),
                reason=reason,
                created_by_user_id=actor_user_id,
                idempotency_key=f"payment_void:{payment.id}:{entry.id}",
            )
        )
    return reversals


def post_expense_recognition(
    db: Session,
    *,
    expense: Expense,
    actor_user_id: str | None = None,
    idempotency_suffix: str | None = None,
) -> JournalEntry | None:
    """Post balanced Expense (+ Input GST if ITC eligible) vs Accounts Payable entry."""
    if expense.total_amount <= Decimal("0.00"):
        return None

    accounts = ensure_default_accounts(db, expense.business_id)
    exp_acct = map_expense_account(
        accounts, category=expense.category, is_cogs=expense.is_cogs
    )
    label = expense.expense_number or expense.description[:40]
    lines: list[JournalLineDraft] = []

    if expense.is_itc_eligible and expense.tax_amount > Decimal("0.00"):
        base_amt = round_money(expense.amount)
        cgst = round_money(expense.cgst_amount)
        sgst = round_money(expense.sgst_amount)
        igst = round_money(expense.igst_amount)
        # Fallback if legacy expense has tax_amount without GST split
        if cgst == Decimal("0.00") and sgst == Decimal("0.00") and igst == Decimal("0.00"):
            cgst = round_money(expense.tax_amount / Decimal("2"))
            sgst = round_money(expense.tax_amount - cgst)

        lines.append(
            JournalLineDraft(
                account_id=exp_acct.id,
                debit=base_amt,
                description=f"{expense.category} — {label}",
            )
        )
        if cgst > Decimal("0.00"):
            lines.append(
                JournalLineDraft(
                    account_id=accounts["1200"].id,
                    debit=cgst,
                    description=f"Input CGST — {label}",
                )
            )
        if sgst > Decimal("0.00"):
            lines.append(
                JournalLineDraft(
                    account_id=accounts["1210"].id,
                    debit=sgst,
                    description=f"Input SGST — {label}",
                )
            )
        if igst > Decimal("0.00"):
            lines.append(
                JournalLineDraft(
                    account_id=accounts["1220"].id,
                    debit=igst,
                    description=f"Input IGST — {label}",
                )
            )
        credit_total = round_money(base_amt + cgst + sgst + igst)
    else:
        credit_total = round_money(expense.total_amount)
        lines.append(
            JournalLineDraft(
                account_id=exp_acct.id,
                debit=credit_total,
                description=f"{expense.category} — {label}",
            )
        )

    lines.append(
        JournalLineDraft(
            account_id=accounts["2000"].id,
            credit=credit_total,
            description=f"Accounts Payable — {label}",
        )
    )

    idem = (
        f"expense_record:{expense.id}:{idempotency_suffix}"
        if idempotency_suffix
        else f"expense_record:{expense.id}"
    )
    return create_posted_journal_entry(
        db,
        business_id=expense.business_id,
        entry_date=expense.expense_date,
        description=f"Expense {label} — {expense.category}",
        lines=lines,
        created_by_user_id=actor_user_id,
        source_type="expense",
        source_id=expense.id,
        idempotency_key=idem,
    )


def post_expense_settlement(
    db: Session,
    *,
    expense: Expense,
    actor_user_id: str | None = None,
    idempotency_suffix: str | None = None,
) -> JournalEntry | None:
    """Post balanced Accounts Payable vs Cash/Bank entry when an expense is paid."""
    if expense.total_amount <= Decimal("0.00"):
        return None

    accounts = ensure_default_accounts(db, expense.business_id)
    settle_acct = map_settlement_account(accounts, expense.payment_method)
    label = expense.expense_number or expense.description[:40]
    total = round_money(expense.total_amount)

    idem = (
        f"expense_paid:{expense.id}:{idempotency_suffix}"
        if idempotency_suffix
        else f"expense_paid:{expense.id}"
    )
    return create_posted_journal_entry(
        db,
        business_id=expense.business_id,
        entry_date=expense.paid_at or expense.expense_date,
        description=f"Expense payment — {label}",
        lines=[
            JournalLineDraft(
                account_id=accounts["2000"].id,
                debit=total,
                description=f"AP settled — {label}",
            ),
            JournalLineDraft(
                account_id=settle_acct.id,
                credit=total,
                description=f"Paid via {(expense.payment_method.value if expense.payment_method else 'bank_transfer')}",
            ),
        ],
        created_by_user_id=actor_user_id,
        source_type="expense_payment",
        source_id=expense.id,
        idempotency_key=idem,
    )


def reverse_expense_entries(
    db: Session,
    *,
    expense: Expense,
    reason: str,
    actor_user_id: str | None = None,
    include_payment: bool = True,
) -> list[JournalEntry]:
    token = uuid4().hex[:8]
    types = ["expense", "expense_payment"] if include_payment else ["expense"]
    reversals: list[JournalEntry] = []
    for src_type in types:
        entries = _find_active_entries_for_source(
            db, business_id=expense.business_id, source_type=src_type, source_id=expense.id
        )
        for entry in entries:
            reversals.append(
                reverse_journal_entry(
                    db,
                    original_entry=entry,
                    reversal_date=date.today(),
                    reason=reason,
                    created_by_user_id=actor_user_id,
                    idempotency_key=f"expense_rev:{entry.id}:{token}",
                )
            )
    return reversals
