from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import (
    get_business_membership,
    get_client_ip,
    require_business_roles,
)
from app.db.session import get_db
from app.models import (
    Account,
    BusinessMember,
    Customer,
    Expense,
    Invoice,
    JournalEntry,
    JournalEntryLine,
    Payment,
    Vendor,
)
from app.models.enums import (
    AccountType,
    BusinessRole,
    ExpenseStatus,
    InvoiceStatus,
    JournalEntryStatus,
)
from app.schemas.bookkeeping import (
    AccountBalanceResponse,
    AccountCreateRequest,
    FinancialSummaryResponse,
    GeneralLedgerRow,
    JournalEntryCreateRequest,
    JournalEntryResponse,
    JournalEntryReverseRequest,
    JournalLineResponse,
    LedgerRecordRow,
    PartyBalanceRow,
)
from app.services.accounting import (
    DEBIT_NORMAL_TYPES,
    JournalLineDraft,
    create_posted_journal_entry,
    ensure_default_accounts,
    reverse_journal_entry,
)
from app.services.audit import record_audit_log
from app.services.invoicing import round_money

router = APIRouter(prefix="/businesses/{business_id}/bookkeeping", tags=["Bookkeeping"])

_ACCOUNTING_WRITE_ROLES = (
    BusinessRole.OWNER,
    BusinessRole.ADMIN,
    BusinessRole.ACCOUNTANT,
)


def _compute_account_balances(
    db: Session,
    business_id: str,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
) -> list[AccountBalanceResponse]:
    ensure_default_accounts(db, business_id)
    accounts = db.scalars(
        select(Account)
        .where(Account.business_id == business_id)
        .order_by(Account.code.asc())
    ).all()

    line_query = (
        select(
            JournalEntryLine.account_id,
            func.coalesce(func.sum(JournalEntryLine.debit), Decimal("0.00")),
            func.coalesce(func.sum(JournalEntryLine.credit), Decimal("0.00")),
        )
        .join(JournalEntry, JournalEntry.id == JournalEntryLine.journal_entry_id)
        .where(JournalEntryLine.business_id == business_id)
    )
    if from_date:
        line_query = line_query.where(JournalEntry.entry_date >= from_date)
    if to_date:
        line_query = line_query.where(JournalEntry.entry_date <= to_date)

    sums_rows = db.execute(line_query.group_by(JournalEntryLine.account_id)).all()
    sums_map: dict[str, tuple[Decimal, Decimal]] = {
        acct_id: (
            round_money(Decimal(str(sum_dr))),
            round_money(Decimal(str(sum_cr))),
        )
        for acct_id, sum_dr, sum_cr in sums_rows
    }

    result: list[AccountBalanceResponse] = []
    for acct in accounts:
        dr, cr = sums_map.get(acct.id, (Decimal("0.00"), Decimal("0.00")))
        balance = (dr - cr) if acct.account_type in DEBIT_NORMAL_TYPES else (cr - dr)
        result.append(
            AccountBalanceResponse(
                id=acct.id,
                code=acct.code,
                name=acct.name,
                account_type=acct.account_type,
                description=acct.description,
                is_system=acct.is_system,
                is_active=acct.is_active,
                total_debit=dr,
                total_credit=cr,
                balance=round_money(balance),
            )
        )
    return result


def _serialize_journal_entry(
    entry: JournalEntry, accounts_map: dict[str, Account]
) -> JournalEntryResponse:
    lines_out: list[JournalLineResponse] = []
    total_dr = Decimal("0.00")
    total_cr = Decimal("0.00")

    for line in entry.lines:
        acct = accounts_map.get(line.account_id)
        total_dr += line.debit
        total_cr += line.credit
        lines_out.append(
            JournalLineResponse(
                id=line.id,
                account_id=line.account_id,
                account_code=acct.code if acct else "?",
                account_name=acct.name if acct else "Unknown",
                account_type=acct.account_type if acct else AccountType.ASSET,
                description=line.description,
                debit=line.debit,
                credit=line.credit,
            )
        )

    return JournalEntryResponse(
        id=entry.id,
        entry_number=entry.entry_number,
        entry_date=entry.entry_date,
        description=entry.description,
        status=entry.status,
        source_type=entry.source_type,
        source_id=entry.source_id,
        reverses_entry_id=entry.reverses_entry_id,
        total_debit=round_money(total_dr),
        total_credit=round_money(total_cr),
        posted_at=entry.posted_at,
        created_at=entry.created_at,
        lines=lines_out,
    )


@router.get("/accounts", response_model=list[AccountBalanceResponse], summary="Chart of accounts with live balances")
def list_accounts(
    business_id: str,
    _membership: BusinessMember = Depends(get_business_membership),
    db: Session = Depends(get_db),
) -> list[AccountBalanceResponse]:
    balances = _compute_account_balances(db, business_id)
    db.commit()
    return balances


@router.post(
    "/accounts",
    response_model=AccountBalanceResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a custom account in the chart of accounts",
)
def create_account(
    business_id: str,
    payload: AccountCreateRequest,
    request: Request,
    membership: BusinessMember = Depends(require_business_roles(*_ACCOUNTING_WRITE_ROLES)),
    db: Session = Depends(get_db),
) -> AccountBalanceResponse:
    ensure_default_accounts(db, business_id)
    code = payload.code.strip().upper()
    existing = db.scalar(
        select(Account.id).where(Account.business_id == business_id, Account.code == code)
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Account code '{code}' already exists in this business.",
        )

    acct = Account(
        business_id=business_id,
        code=code,
        name=payload.name.strip(),
        account_type=payload.account_type,
        description=payload.description.strip() if payload.description else None,
        is_system=False,
        is_active=True,
    )
    db.add(acct)
    db.flush()
    record_audit_log(
        db,
        action="account.created",
        entity_type="account",
        entity_id=acct.id,
        actor_user_id=membership.user_id,
        business_id=business_id,
        ip_address=get_client_ip(request),
        details={"code": acct.code, "name": acct.name, "type": acct.account_type.value},
    )
    db.commit()
    db.refresh(acct)
    return AccountBalanceResponse(
        id=acct.id,
        code=acct.code,
        name=acct.name,
        account_type=acct.account_type,
        description=acct.description,
        is_system=acct.is_system,
        is_active=acct.is_active,
    )


@router.get("/summary", response_model=FinancialSummaryResponse, summary="Profit & Loss and Trial Balance report")
def get_financial_summary(
    business_id: str,
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    _membership: BusinessMember = Depends(get_business_membership),
    db: Session = Depends(get_db),
) -> FinancialSummaryResponse:
    balances = _compute_account_balances(db, business_id, from_date=from_date, to_date=to_date)

    revenue = Decimal("0.00")
    cogs = Decimal("0.00")
    operating_expenses = Decimal("0.00")
    tb_debits = Decimal("0.00")
    tb_credits = Decimal("0.00")

    for acct in balances:
        tb_debits += acct.total_debit
        tb_credits += acct.total_credit
        if acct.account_type == AccountType.REVENUE:
            revenue += acct.balance
        elif acct.account_type == AccountType.EXPENSE:
            if acct.code == "5000":
                cogs += acct.balance
            else:
                operating_expenses += acct.balance

    revenue = round_money(revenue)
    cogs = round_money(cogs)
    operating_expenses = round_money(operating_expenses)
    total_expenses = round_money(cogs + operating_expenses)
    gross_profit = round_money(revenue - cogs)
    net_profit = round_money(gross_profit - operating_expenses)

    # Current calendar month expenses directly from Expense accounts
    today = date.today()
    month_start = today.replace(day=1)
    month_exp_rows = db.execute(
        select(
            func.coalesce(func.sum(JournalEntryLine.debit), Decimal("0.00")),
            func.coalesce(func.sum(JournalEntryLine.credit), Decimal("0.00")),
        )
        .join(JournalEntry, JournalEntry.id == JournalEntryLine.journal_entry_id)
        .join(Account, Account.id == JournalEntryLine.account_id)
        .where(
            JournalEntryLine.business_id == business_id,
            Account.account_type == AccountType.EXPENSE,
            JournalEntry.entry_date >= month_start,
            JournalEntry.entry_date <= today,
        )
    ).one()
    monthly_expenses = round_money(Decimal(str(month_exp_rows[0])) - Decimal(str(month_exp_rows[1])))

    tb_debits = round_money(tb_debits)
    tb_credits = round_money(tb_credits)
    db.commit()

    return FinancialSummaryResponse(
        from_date=from_date,
        to_date=to_date,
        revenue=revenue,
        cogs=cogs,
        gross_profit=gross_profit,
        operating_expenses=operating_expenses,
        total_expenses=total_expenses,
        net_profit=net_profit,
        monthly_expenses=monthly_expenses,
        trial_balance_debits=tb_debits,
        trial_balance_credits=tb_credits,
        is_balanced=(tb_debits == tb_credits),
        account_balances=balances,
    )


@router.get("/journal-entries", response_model=list[JournalEntryResponse], summary="List double-entry journal entries")
def list_journal_entries(
    business_id: str,
    source_type: str | None = Query(default=None, max_length=50),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    _membership: BusinessMember = Depends(get_business_membership),
    db: Session = Depends(get_db),
) -> list[JournalEntryResponse]:
    accounts_list = db.scalars(select(Account).where(Account.business_id == business_id)).all()
    accounts_map = {a.id: a for a in accounts_list}

    query = (
        select(JournalEntry)
        .options(selectinload(JournalEntry.lines))
        .where(JournalEntry.business_id == business_id)
    )
    if source_type:
        query = query.where(JournalEntry.source_type == source_type)
    if from_date:
        query = query.where(JournalEntry.entry_date >= from_date)
    if to_date:
        query = query.where(JournalEntry.entry_date <= to_date)

    entries = db.scalars(query.order_by(JournalEntry.entry_date.desc(), JournalEntry.created_at.desc())).all()
    return [_serialize_journal_entry(entry, accounts_map) for entry in entries]


@router.post(
    "/journal-entries",
    response_model=JournalEntryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a manual balanced double-entry journal entry",
)
def create_manual_journal_entry(
    business_id: str,
    payload: JournalEntryCreateRequest,
    request: Request,
    membership: BusinessMember = Depends(require_business_roles(*_ACCOUNTING_WRITE_ROLES)),
    db: Session = Depends(get_db),
) -> JournalEntryResponse:
    try:
        entry = create_posted_journal_entry(
            db,
            business_id=business_id,
            entry_date=payload.entry_date,
            description=payload.description.strip(),
            lines=[
                JournalLineDraft(
                    account_id=line.account_id,
                    debit=line.debit,
                    credit=line.credit,
                    description=line.description,
                )
                for line in payload.lines
            ],
            created_by_user_id=membership.user_id,
            source_type="manual",
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    record_audit_log(
        db,
        action="journal.created",
        entity_type="journal_entry",
        entity_id=entry.id,
        actor_user_id=membership.user_id,
        business_id=business_id,
        ip_address=get_client_ip(request),
        details={"entry_number": entry.entry_number, "description": entry.description},
    )
    db.commit()

    loaded = db.scalar(
        select(JournalEntry).options(selectinload(JournalEntry.lines)).where(JournalEntry.id == entry.id)
    )
    assert loaded is not None
    accounts_map = {a.id: a for a in db.scalars(select(Account).where(Account.business_id == business_id)).all()}
    return _serialize_journal_entry(loaded, accounts_map)


@router.post(
    "/journal-entries/{entry_id}/reverse",
    response_model=JournalEntryResponse,
    summary="Reverse a posted journal entry with an audit-safe compensating entry",
)
def reverse_entry_endpoint(
    business_id: str,
    entry_id: str,
    payload: JournalEntryReverseRequest,
    request: Request,
    membership: BusinessMember = Depends(require_business_roles(*_ACCOUNTING_WRITE_ROLES)),
    db: Session = Depends(get_db),
) -> JournalEntryResponse:
    original = db.scalar(
        select(JournalEntry).where(
            JournalEntry.id == entry_id,
            JournalEntry.business_id == business_id,
        )
    )
    if original is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Journal entry not found.")
    if original.status == JournalEntryStatus.VOIDED:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Journal entry has already been reversed.")

    try:
        reversal = reverse_journal_entry(
            db,
            original_entry=original,
            reversal_date=payload.reversal_date or date.today(),
            reason=payload.reason.strip(),
            created_by_user_id=membership.user_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    record_audit_log(
        db,
        action="journal.reversed",
        entity_type="journal_entry",
        entity_id=original.id,
        actor_user_id=membership.user_id,
        business_id=business_id,
        ip_address=get_client_ip(request),
        details={
            "original_entry": original.entry_number,
            "reversal_entry": reversal.entry_number,
            "reason": payload.reason.strip(),
        },
    )
    db.commit()

    loaded = db.scalar(
        select(JournalEntry).options(selectinload(JournalEntry.lines)).where(JournalEntry.id == reversal.id)
    )
    assert loaded is not None
    accounts_map = {a.id: a for a in db.scalars(select(Account).where(Account.business_id == business_id)).all()}
    return _serialize_journal_entry(loaded, accounts_map)


@router.get("/general-ledger", response_model=list[GeneralLedgerRow], summary="General ledger entries with running balance")
def get_general_ledger(
    business_id: str,
    account_id: str | None = Query(default=None, max_length=36),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    _membership: BusinessMember = Depends(get_business_membership),
    db: Session = Depends(get_db),
) -> list[GeneralLedgerRow]:
    query = (
        select(JournalEntryLine, JournalEntry, Account)
        .join(JournalEntry, JournalEntry.id == JournalEntryLine.journal_entry_id)
        .join(Account, Account.id == JournalEntryLine.account_id)
        .where(JournalEntryLine.business_id == business_id)
    )
    if account_id:
        query = query.where(JournalEntryLine.account_id == account_id)
    if from_date:
        query = query.where(JournalEntry.entry_date >= from_date)
    if to_date:
        query = query.where(JournalEntry.entry_date <= to_date)

    rows = db.execute(
        query.order_by(JournalEntry.entry_date.asc(), JournalEntry.created_at.asc(), JournalEntryLine.id.asc())
    ).all()

    running_by_account: dict[str, Decimal] = {}
    out: list[GeneralLedgerRow] = []
    for line, entry, acct in rows:
        prev = running_by_account.get(acct.id, Decimal("0.00"))
        delta = (line.debit - line.credit) if acct.account_type in DEBIT_NORMAL_TYPES else (line.credit - line.debit)
        curr = round_money(prev + delta)
        running_by_account[acct.id] = curr
        out.append(
            GeneralLedgerRow(
                entry_id=entry.id,
                entry_number=entry.entry_number,
                entry_date=entry.entry_date,
                source_type=entry.source_type,
                account_code=acct.code,
                account_name=acct.name,
                account_type=acct.account_type,
                description=line.description or entry.description,
                debit=line.debit,
                credit=line.credit,
                running_balance=curr,
            )
        )
    return out


@router.get("/ledgers/{ledger_type}", response_model=list[LedgerRecordRow], summary="Sales, purchase, expense, or payment ledger")
def get_sub_ledger(
    business_id: str,
    ledger_type: Literal["sales", "purchases", "expenses", "payments"],
    _membership: BusinessMember = Depends(get_business_membership),
    db: Session = Depends(get_db),
) -> list[LedgerRecordRow]:
    if ledger_type == "sales":
        rows = db.execute(
            select(Invoice, Customer.name)
            .join(Customer, Customer.id == Invoice.customer_id)
            .where(
                Invoice.business_id == business_id,
                Invoice.status.not_in([InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED]),
            )
            .order_by(Invoice.issue_date.desc())
        ).all()
        return [
            LedgerRecordRow(
                record_id=inv.id,
                record_date=inv.issue_date,
                reference=inv.invoice_number,
                party_name=cname,
                category_or_status=inv.status.value,
                amount=round_money(inv.subtotal - inv.discount_amount),
                tax_amount=inv.tax_amount,
                total_amount=inv.total_amount,
                paid_or_balance=max(Decimal("0.00"), round_money(inv.total_amount - inv.amount_paid)),
            )
            for inv, cname in rows
        ]

    if ledger_type == "payments":
        rows = db.execute(
            select(Payment, Customer.name, Invoice.invoice_number)
            .outerjoin(Customer, Customer.id == Payment.customer_id)
            .outerjoin(Invoice, Invoice.id == Payment.invoice_id)
            .where(Payment.business_id == business_id, Payment.is_voided.is_(False))
            .order_by(Payment.payment_date.desc())
        ).all()
        return [
            LedgerRecordRow(
                record_id=pay.id,
                record_date=pay.payment_date,
                reference=pay.receipt_number or pay.reference_number or pay.id[:8],
                party_name=cname,
                category_or_status=f"{pay.method.value} ({inv_num or 'unlinked'})",
                amount=pay.amount,
                tax_amount=Decimal("0.00"),
                total_amount=pay.amount,
                paid_or_balance=Decimal("0.00"),
            )
            for pay, cname, inv_num in rows
        ]

    # "purchases" shows vendor-linked bills / COGS; "expenses" shows all active posted expenses
    query = (
        select(Expense, Vendor.name)
        .outerjoin(Vendor, Vendor.id == Expense.vendor_id)
        .where(
            Expense.business_id == business_id,
            Expense.is_archived.is_(False),
            Expense.status.not_in([ExpenseStatus.DRAFT, ExpenseStatus.CANCELLED]),
        )
    )
    if ledger_type == "purchases":
        query = query.where((Expense.vendor_id.is_not(None)) | (Expense.is_cogs.is_(True)))

    rows = db.execute(query.order_by(Expense.expense_date.desc())).all()
    return [
        LedgerRecordRow(
            record_id=exp.id,
            record_date=exp.expense_date,
            reference=exp.expense_number or exp.bill_number or exp.id[:8],
            party_name=vname,
            category_or_status=f"{exp.category} ({exp.status.value})",
            amount=exp.amount,
            tax_amount=exp.tax_amount,
            total_amount=exp.total_amount,
            paid_or_balance=Decimal("0.00") if exp.status == ExpenseStatus.PAID else exp.total_amount,
        )
        for exp, vname in rows
    ]


@router.get("/customer-balances", response_model=list[PartyBalanceRow], summary="Customer receivable balances")
def get_customer_balances(
    business_id: str,
    _membership: BusinessMember = Depends(get_business_membership),
    db: Session = Depends(get_db),
) -> list[PartyBalanceRow]:
    rows = db.execute(
        select(
            Customer.id,
            Customer.name,
            Customer.gstin,
            func.coalesce(func.sum(Invoice.total_amount), Decimal("0.00")),
            func.coalesce(func.sum(Invoice.amount_paid), Decimal("0.00")),
        )
        .join(Invoice, Invoice.customer_id == Customer.id)
        .where(
            Customer.business_id == business_id,
            Invoice.business_id == business_id,
            Invoice.status.not_in([InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED]),
        )
        .group_by(Customer.id, Customer.name, Customer.gstin)
        .order_by(Customer.name.asc())
    ).all()
    return [
        PartyBalanceRow(
            party_id=cid,
            name=name,
            gstin=gstin,
            total_billed=round_money(Decimal(str(billed))),
            total_settled=round_money(Decimal(str(paid))),
            balance=max(Decimal("0.00"), round_money(Decimal(str(billed)) - Decimal(str(paid)))),
        )
        for cid, name, gstin, billed, paid in rows
    ]


@router.get("/vendor-balances", response_model=list[PartyBalanceRow], summary="Vendor payable balances")
def get_vendor_balances(
    business_id: str,
    _membership: BusinessMember = Depends(get_business_membership),
    db: Session = Depends(get_db),
) -> list[PartyBalanceRow]:
    rows = db.execute(
        select(
            Vendor.id,
            Vendor.name,
            Vendor.gstin,
            Expense.status,
            func.coalesce(func.sum(Expense.total_amount), Decimal("0.00")),
        )
        .join(Expense, Expense.vendor_id == Vendor.id)
        .where(
            Vendor.business_id == business_id,
            Expense.business_id == business_id,
            Expense.is_archived.is_(False),
            Expense.status.not_in([ExpenseStatus.DRAFT, ExpenseStatus.CANCELLED]),
        )
        .group_by(Vendor.id, Vendor.name, Vendor.gstin, Expense.status)
    ).all()

    agg: dict[str, list[object]] = {}
    for vid, name, gstin, exp_status, amt in rows:
        item = agg.setdefault(vid, [name, gstin, Decimal("0.00"), Decimal("0.00")])
        val = round_money(Decimal(str(amt)))
        item[2] = round_money(Decimal(str(item[2])) + val)
        if exp_status == ExpenseStatus.PAID:
            item[3] = round_money(Decimal(str(item[3])) + val)

    return sorted(
        [
            PartyBalanceRow(
                party_id=vid,
                name=str(vals[0]),
                gstin=vals[1],  # type: ignore[arg-type]
                total_billed=Decimal(str(vals[2])),
                total_settled=Decimal(str(vals[3])),
                balance=max(Decimal("0.00"), round_money(Decimal(str(vals[2])) - Decimal(str(vals[3])))),
            )
            for vid, vals in agg.items()
        ],
        key=lambda r: r.balance,
        reverse=True,
    )
