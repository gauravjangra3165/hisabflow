from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, Response, UploadFile, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import (
    get_business_membership,
    get_client_ip,
    require_business_roles,
)
from app.core.security import utc_now
from app.db.session import get_db
from app.models import (
    BusinessMember,
    Document,
    Expense,
    GSTRecord,
    Transaction,
    Vendor,
)
from app.models.enums import (
    BusinessRole,
    DocumentEntityType,
    ExpenseStatus,
    GSTRecordType,
    PaymentMethod,
    TransactionType,
)
from app.schemas.expense import (
    CategoryExpenseTotal,
    ExpenseArchiveRequest,
    ExpenseCreateRequest,
    ExpenseMarkPaidRequest,
    ExpenseReceiptInfo,
    ExpenseReportResponse,
    ExpenseResponse,
    ExpenseUpdateRequest,
    MonthlyExpenseTotal,
)
from app.services.accounting import (
    EXPENSE_CATEGORIES,
    generate_next_expense_number,
    post_expense_recognition,
    post_expense_settlement,
    reverse_expense_entries,
)
from app.services.audit import record_audit_log
from app.services.invoicing import ALLOWED_GST_RATES, round_money
from app.services.storage import resolve_receipt_path, save_receipt_file

router = APIRouter(prefix="/businesses/{business_id}/expenses", tags=["Expenses"])

_WRITE_ROLES = (
    BusinessRole.OWNER,
    BusinessRole.ADMIN,
    BusinessRole.ACCOUNTANT,
    BusinessRole.MEMBER,
)
_ADMIN_ROLES = (
    BusinessRole.OWNER,
    BusinessRole.ADMIN,
    BusinessRole.ACCOUNTANT,
)


def _calculate_expense_tax(
    *, amount: Decimal, tax_rate: Decimal, is_inter_state: bool
) -> tuple[Decimal, Decimal, Decimal, Decimal, Decimal]:
    base = round_money(amount)
    rate = round_money(tax_rate)
    if base < Decimal("0.00"):
        raise ValueError("Expense amount cannot be negative.")
    if rate.normalize() not in {r.normalize() for r in ALLOWED_GST_RATES}:
        allowed = ", ".join(str(r) for r in sorted(ALLOWED_GST_RATES))
        raise ValueError(f"GST rate {rate}% is invalid. Allowed: {allowed}%.")

    tax_total = round_money(base * rate / Decimal("100"))
    if is_inter_state:
        cgst, sgst, igst = Decimal("0.00"), Decimal("0.00"), tax_total
    else:
        cgst = round_money(tax_total / Decimal("2"))
        sgst = tax_total - cgst
        igst = Decimal("0.00")

    return base, tax_total, cgst, sgst, igst


def _sync_expense_gst_record(
    db: Session, *, expense: Expense, vendor: Vendor | None
) -> None:
    existing = db.scalar(
        select(GSTRecord).where(
            GSTRecord.business_id == expense.business_id,
            GSTRecord.expense_id == expense.id,
        )
    )
    should_exist = (
        not expense.is_archived
        and expense.status not in {ExpenseStatus.DRAFT, ExpenseStatus.CANCELLED}
        and expense.tax_amount > Decimal("0.00")
    )
    if not should_exist:
        if existing is not None:
            db.delete(existing)
        return

    period = expense.expense_date.strftime("%Y-%m")
    if existing is None:
        db.add(
            GSTRecord(
                business_id=expense.business_id,
                expense_id=expense.id,
                record_type=GSTRecordType.INWARD_SUPPLY,
                filing_period=period,
                record_date=expense.expense_date,
                counterparty_gstin=vendor.gstin if vendor else None,
                place_of_supply=vendor.state_code if vendor else None,
                taxable_value=expense.amount,
                cgst_amount=expense.cgst_amount,
                sgst_amount=expense.sgst_amount,
                igst_amount=expense.igst_amount,
            )
        )
    else:
        existing.filing_period = period
        existing.record_date = expense.expense_date
        existing.counterparty_gstin = vendor.gstin if vendor else None
        existing.place_of_supply = vendor.state_code if vendor else None
        existing.taxable_value = expense.amount
        existing.cgst_amount = expense.cgst_amount
        existing.sgst_amount = expense.sgst_amount
        existing.igst_amount = expense.igst_amount


def _load_receipts_map(
    db: Session, business_id: str, expense_ids: list[str]
) -> dict[str, list[ExpenseReceiptInfo]]:
    if not expense_ids:
        return {}
    docs = db.scalars(
        select(Document)
        .where(
            Document.business_id == business_id,
            Document.entity_type == DocumentEntityType.EXPENSE,
            Document.entity_id.in_(expense_ids),
        )
        .order_by(Document.created_at.desc())
    ).all()
    mapping: dict[str, list[ExpenseReceiptInfo]] = {}
    for doc in docs:
        if not doc.entity_id:
            continue
        mapping.setdefault(doc.entity_id, []).append(
            ExpenseReceiptInfo(
                id=doc.id,
                file_name=doc.file_name,
                content_type=doc.content_type,
                file_size_bytes=doc.file_size_bytes,
                created_at=doc.created_at,
            )
        )
    return mapping


def _to_response(
    expense: Expense,
    vendor_name: str | None,
    receipts: list[ExpenseReceiptInfo],
) -> ExpenseResponse:
    return ExpenseResponse(
        id=expense.id,
        business_id=expense.business_id,
        expense_number=expense.expense_number,
        vendor_id=expense.vendor_id,
        vendor_name=vendor_name,
        expense_date=expense.expense_date,
        paid_at=expense.paid_at,
        category=expense.category,
        description=expense.description,
        bill_number=expense.bill_number,
        currency_code=expense.currency_code,
        amount=expense.amount,
        tax_amount=expense.tax_amount,
        cgst_amount=expense.cgst_amount,
        sgst_amount=expense.sgst_amount,
        igst_amount=expense.igst_amount,
        total_amount=expense.total_amount,
        is_itc_eligible=expense.is_itc_eligible,
        is_cogs=expense.is_cogs,
        payment_method=expense.payment_method,
        status=expense.status,
        notes=expense.notes,
        is_archived=expense.is_archived,
        archived_at=expense.archived_at,
        archive_reason=expense.archive_reason,
        receipts=receipts,
        created_at=expense.created_at,
        updated_at=expense.updated_at,
    )


@router.get("/reports", response_model=ExpenseReportResponse, summary="Monthly and category-wise expense reports")
def get_expense_reports(
    business_id: str,
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    _membership: BusinessMember = Depends(get_business_membership),
    db: Session = Depends(get_db),
) -> ExpenseReportResponse:
    query = select(Expense).where(
        Expense.business_id == business_id,
        Expense.is_archived.is_(False),
        Expense.status.not_in([ExpenseStatus.DRAFT, ExpenseStatus.CANCELLED]),
    )
    if from_date:
        query = query.where(Expense.expense_date >= from_date)
    if to_date:
        query = query.where(Expense.expense_date <= to_date)

    expenses = db.scalars(query).all()
    total_exp = Decimal("0.00")
    total_tax = Decimal("0.00")
    total_itc = Decimal("0.00")
    paid_total = Decimal("0.00")
    unpaid_total = Decimal("0.00")
    cat_map: dict[str, list[object]] = {}
    month_map: dict[str, list[object]] = {}

    for exp in expenses:
        total_exp += exp.total_amount
        total_tax += exp.tax_amount
        if exp.is_itc_eligible:
            total_itc += exp.tax_amount
        if exp.status == ExpenseStatus.PAID:
            paid_total += exp.total_amount
        else:
            unpaid_total += exp.total_amount

        cat_entry = cat_map.setdefault(
            exp.category, [0, Decimal("0.00"), Decimal("0.00"), Decimal("0.00")]
        )
        cat_entry[0] = int(cat_entry[0]) + 1  # type: ignore[arg-type]
        cat_entry[1] = Decimal(str(cat_entry[1])) + exp.amount
        cat_entry[2] = Decimal(str(cat_entry[2])) + exp.tax_amount
        cat_entry[3] = Decimal(str(cat_entry[3])) + exp.total_amount

        month_key = exp.expense_date.strftime("%Y-%m")
        m_entry = month_map.setdefault(
            month_key, [0, Decimal("0.00"), Decimal("0.00"), Decimal("0.00")]
        )
        m_entry[0] = int(m_entry[0]) + 1  # type: ignore[arg-type]
        m_entry[1] = Decimal(str(m_entry[1])) + exp.amount
        m_entry[2] = Decimal(str(m_entry[2])) + exp.tax_amount
        m_entry[3] = Decimal(str(m_entry[3])) + exp.total_amount

    by_category = sorted(
        [
            CategoryExpenseTotal(
                category=cat,
                count=int(vals[0]),  # type: ignore[arg-type]
                base_amount=round_money(Decimal(str(vals[1]))),
                tax_amount=round_money(Decimal(str(vals[2]))),
                total_amount=round_money(Decimal(str(vals[3]))),
            )
            for cat, vals in cat_map.items()
        ],
        key=lambda r: r.total_amount,
        reverse=True,
    )
    by_month = sorted(
        [
            MonthlyExpenseTotal(
                month=month,
                count=int(vals[0]),  # type: ignore[arg-type]
                base_amount=round_money(Decimal(str(vals[1]))),
                tax_amount=round_money(Decimal(str(vals[2]))),
                total_amount=round_money(Decimal(str(vals[3]))),
            )
            for month, vals in month_map.items()
        ],
        key=lambda r: r.month,
    )

    return ExpenseReportResponse(
        total_expenses=round_money(total_exp),
        total_tax=round_money(total_tax),
        total_itc_eligible=round_money(total_itc),
        paid_expenses=round_money(paid_total),
        unpaid_expenses=round_money(unpaid_total),
        expense_count=len(expenses),
        categories=EXPENSE_CATEGORIES,
        by_category=by_category,
        by_month=by_month,
    )


@router.get("", response_model=list[ExpenseResponse], summary="List, search, and filter expenses")
def list_expenses(
    business_id: str,
    search: str | None = Query(default=None, max_length=120),
    category: str | None = Query(default=None, max_length=100),
    vendor_id: str | None = Query(default=None, max_length=36),
    payment_method: PaymentMethod | None = Query(default=None),
    status_filter: ExpenseStatus | None = Query(default=None, alias="status"),
    archive_state: Literal["active", "archived", "all"] = Query(default="active"),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    _membership: BusinessMember = Depends(get_business_membership),
    db: Session = Depends(get_db),
) -> list[ExpenseResponse]:
    query = (
        select(Expense, Vendor.name)
        .outerjoin(Vendor, Vendor.id == Expense.vendor_id)
        .where(Expense.business_id == business_id)
    )
    if archive_state == "active":
        query = query.where(Expense.is_archived.is_(False))
    elif archive_state == "archived":
        query = query.where(Expense.is_archived.is_(True))

    if category:
        query = query.where(Expense.category == category)
    if vendor_id:
        query = query.where(Expense.vendor_id == vendor_id)
    if payment_method is not None:
        query = query.where(Expense.payment_method == payment_method)
    if status_filter is not None:
        query = query.where(Expense.status == status_filter)
    if from_date:
        query = query.where(Expense.expense_date >= from_date)
    if to_date:
        query = query.where(Expense.expense_date <= to_date)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        query = query.where(
            or_(
                Expense.expense_number.ilike(pattern),
                Expense.description.ilike(pattern),
                Expense.bill_number.ilike(pattern),
                Expense.category.ilike(pattern),
                Vendor.name.ilike(pattern),
            )
        )

    rows = db.execute(query.order_by(Expense.expense_date.desc(), Expense.created_at.desc())).all()
    receipts_map = _load_receipts_map(db, business_id, [exp.id for exp, _ in rows])
    return [_to_response(exp, vname, receipts_map.get(exp.id, [])) for exp, vname in rows]


@router.post(
    "",
    response_model=ExpenseResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an expense and post balanced double-entry accounting records",
)
def create_expense(
    business_id: str,
    payload: ExpenseCreateRequest,
    request: Request,
    membership: BusinessMember = Depends(require_business_roles(*_WRITE_ROLES)),
    db: Session = Depends(get_db),
) -> ExpenseResponse:
    vendor: Vendor | None = None
    if payload.vendor_id:
        vendor = db.scalar(
            select(Vendor).where(Vendor.id == payload.vendor_id, Vendor.business_id == business_id)
        )
        if vendor is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Selected vendor was not found in this business.",
            )

    try:
        base_amt, tax_amt, cgst, sgst, igst = _calculate_expense_tax(
            amount=payload.amount,
            tax_rate=payload.tax_rate,
            is_inter_state=payload.is_inter_state,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    total_amt = round_money(base_amt + tax_amt)
    expense_number = generate_next_expense_number(db, business_id, payload.expense_date)
    is_paid = payload.status == ExpenseStatus.PAID

    expense = Expense(
        business_id=business_id,
        vendor_id=vendor.id if vendor else None,
        recorded_by_user_id=membership.user_id,
        expense_number=expense_number,
        expense_date=payload.expense_date,
        paid_at=(payload.paid_at or payload.expense_date) if is_paid else None,
        category=payload.category,
        description=payload.description,
        bill_number=payload.bill_number,
        currency_code="INR",
        amount=base_amt,
        tax_amount=tax_amt,
        cgst_amount=cgst,
        sgst_amount=sgst,
        igst_amount=igst,
        total_amount=total_amt,
        is_itc_eligible=payload.is_itc_eligible,
        is_cogs=payload.is_cogs,
        payment_method=payload.payment_method,
        status=payload.status,
        notes=payload.notes,
        is_archived=False,
    )
    db.add(expense)
    db.flush()

    if expense.status != ExpenseStatus.DRAFT:
        post_expense_recognition(db, expense=expense, actor_user_id=membership.user_id)
        if is_paid:
            post_expense_settlement(db, expense=expense, actor_user_id=membership.user_id)
            db.add(
                Transaction(
                    business_id=business_id,
                    expense_id=expense.id,
                    transaction_date=expense.paid_at or expense.expense_date,
                    transaction_type=TransactionType.DEBIT,
                    amount=total_amt,
                    currency_code="INR",
                    category=expense.category,
                    description=f"Expense {expense_number}: {expense.description}",
                    reference_number=expense.bill_number or expense_number,
                )
            )

    _sync_expense_gst_record(db, expense=expense, vendor=vendor)

    record_audit_log(
        db,
        action="expense.created",
        entity_type="expense",
        entity_id=expense.id,
        actor_user_id=membership.user_id,
        business_id=business_id,
        ip_address=get_client_ip(request),
        details={
            "expense_number": expense_number,
            "category": expense.category,
            "total_amount": str(total_amt),
            "status": expense.status.value,
        },
    )
    db.commit()
    db.refresh(expense)
    return _to_response(expense, vendor.name if vendor else None, [])


@router.get("/{expense_id}", response_model=ExpenseResponse, summary="Get expense details")
def get_expense(
    business_id: str,
    expense_id: str,
    _membership: BusinessMember = Depends(get_business_membership),
    db: Session = Depends(get_db),
) -> ExpenseResponse:
    expense = db.scalar(
        select(Expense).where(Expense.id == expense_id, Expense.business_id == business_id)
    )
    if expense is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense not found.")
    vendor = db.get(Vendor, expense.vendor_id) if expense.vendor_id else None
    receipts = _load_receipts_map(db, business_id, [expense.id]).get(expense.id, [])
    return _to_response(expense, vendor.name if vendor else None, receipts)


@router.patch(
    "/{expense_id}",
    response_model=ExpenseResponse,
    summary="Edit/correct an expense with balanced accounting reversal and re-posting",
)
def update_expense(
    business_id: str,
    expense_id: str,
    payload: ExpenseUpdateRequest,
    request: Request,
    membership: BusinessMember = Depends(require_business_roles(*_WRITE_ROLES)),
    db: Session = Depends(get_db),
) -> ExpenseResponse:
    expense = db.scalar(
        select(Expense).where(Expense.id == expense_id, Expense.business_id == business_id)
    )
    if expense is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense not found.")
    if expense.is_archived:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Archived expenses cannot be modified.",
        )

    vendor: Vendor | None = db.get(Vendor, expense.vendor_id) if expense.vendor_id else None
    if "vendor_id" in payload.model_fields_set:
        if payload.vendor_id:
            vendor = db.scalar(
                select(Vendor).where(
                    Vendor.id == payload.vendor_id, Vendor.business_id == business_id
                )
            )
            if vendor is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Selected vendor was not found in this business.",
                )
            expense.vendor_id = vendor.id
        else:
            vendor = None
            expense.vendor_id = None

    if payload.expense_date is not None:
        expense.expense_date = payload.expense_date
    if payload.category is not None:
        expense.category = payload.category.strip()
    if payload.description is not None:
        expense.description = payload.description.strip()
    if "bill_number" in payload.model_fields_set:
        expense.bill_number = payload.bill_number.strip() if payload.bill_number else None
    if payload.is_itc_eligible is not None:
        expense.is_itc_eligible = payload.is_itc_eligible
    if payload.is_cogs is not None:
        expense.is_cogs = payload.is_cogs
    if payload.payment_method is not None:
        expense.payment_method = payload.payment_method
    if "notes" in payload.model_fields_set:
        expense.notes = payload.notes.strip() if payload.notes else None

    if payload.amount is not None or payload.tax_rate is not None or payload.is_inter_state is not None:
        new_base = payload.amount if payload.amount is not None else expense.amount
        if payload.tax_rate is not None:
            new_rate = payload.tax_rate
        elif expense.amount > Decimal("0.00"):
            new_rate = round_money(expense.tax_amount * Decimal("100") / expense.amount)
        else:
            new_rate = Decimal("0.00")
        new_inter = (
            payload.is_inter_state
            if payload.is_inter_state is not None
            else (expense.igst_amount > Decimal("0.00"))
        )
        try:
            base_amt, tax_amt, cgst, sgst, igst = _calculate_expense_tax(
                amount=new_base, tax_rate=new_rate, is_inter_state=new_inter
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        expense.amount = base_amt
        expense.tax_amount = tax_amt
        expense.cgst_amount = cgst
        expense.sgst_amount = sgst
        expense.igst_amount = igst
        expense.total_amount = round_money(base_amt + tax_amt)

    db.flush()

    # Reverse old posted journal entries & re-post corrected balanced entries (no double-counting!)
    if expense.status not in {ExpenseStatus.DRAFT, ExpenseStatus.CANCELLED}:
        reverse_expense_entries(
            db,
            expense=expense,
            reason=payload.correction_reason,
            actor_user_id=membership.user_id,
            include_payment=(expense.status == ExpenseStatus.PAID),
        )
        suffix = uuid4().hex[:8]
        post_expense_recognition(
            db, expense=expense, actor_user_id=membership.user_id, idempotency_suffix=suffix
        )
        if expense.status == ExpenseStatus.PAID:
            post_expense_settlement(
                db, expense=expense, actor_user_id=membership.user_id, idempotency_suffix=suffix
            )

    _sync_expense_gst_record(db, expense=expense, vendor=vendor)

    record_audit_log(
        db,
        action="expense.updated",
        entity_type="expense",
        entity_id=expense.id,
        actor_user_id=membership.user_id,
        business_id=business_id,
        ip_address=get_client_ip(request),
        details={
            "expense_number": expense.expense_number,
            "reason": payload.correction_reason,
            "total_amount": str(expense.total_amount),
        },
    )
    db.commit()
    db.refresh(expense)
    receipts = _load_receipts_map(db, business_id, [expense.id]).get(expense.id, [])
    return _to_response(expense, vendor.name if vendor else None, receipts)


@router.post(
    "/{expense_id}/mark-paid",
    response_model=ExpenseResponse,
    summary="Mark an expense as paid and post settlement accounting entry",
)
def mark_expense_paid(
    business_id: str,
    expense_id: str,
    payload: ExpenseMarkPaidRequest,
    request: Request,
    membership: BusinessMember = Depends(require_business_roles(*_WRITE_ROLES)),
    db: Session = Depends(get_db),
) -> ExpenseResponse:
    expense = db.scalar(
        select(Expense).where(Expense.id == expense_id, Expense.business_id == business_id)
    )
    if expense is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense not found.")
    if expense.is_archived:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Archived expense cannot be paid.")
    if expense.status == ExpenseStatus.PAID:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Expense is already marked paid.")

    if expense.status == ExpenseStatus.DRAFT:
        post_expense_recognition(db, expense=expense, actor_user_id=membership.user_id)

    expense.status = ExpenseStatus.PAID
    expense.paid_at = payload.paid_at
    expense.payment_method = payload.payment_method
    db.flush()

    post_expense_settlement(db, expense=expense, actor_user_id=membership.user_id)
    db.add(
        Transaction(
            business_id=business_id,
            expense_id=expense.id,
            transaction_date=payload.paid_at,
            transaction_type=TransactionType.DEBIT,
            amount=expense.total_amount,
            currency_code="INR",
            category=expense.category,
            description=f"Expense paid {expense.expense_number or expense.id[:8]}: {expense.description}",
            reference_number=expense.bill_number or expense.expense_number,
        )
    )
    vendor = db.get(Vendor, expense.vendor_id) if expense.vendor_id else None
    _sync_expense_gst_record(db, expense=expense, vendor=vendor)

    record_audit_log(
        db,
        action="expense.paid",
        entity_type="expense",
        entity_id=expense.id,
        actor_user_id=membership.user_id,
        business_id=business_id,
        ip_address=get_client_ip(request),
        details={
            "expense_number": expense.expense_number,
            "paid_at": payload.paid_at.isoformat(),
            "method": payload.payment_method.value,
            "amount": str(expense.total_amount),
        },
    )
    db.commit()
    db.refresh(expense)
    receipts = _load_receipts_map(db, business_id, [expense.id]).get(expense.id, [])
    return _to_response(expense, vendor.name if vendor else None, receipts)


@router.post(
    "/{expense_id}/archive",
    response_model=ExpenseResponse,
    summary="Archive an expense and reverse its accounting entries with full audit trail",
)
def archive_expense(
    business_id: str,
    expense_id: str,
    payload: ExpenseArchiveRequest,
    request: Request,
    membership: BusinessMember = Depends(require_business_roles(*_ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> ExpenseResponse:
    expense = db.scalar(
        select(Expense).where(Expense.id == expense_id, Expense.business_id == business_id)
    )
    if expense is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense not found.")
    if expense.is_archived:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Expense is already archived.")

    was_paid = expense.status == ExpenseStatus.PAID
    expense.is_archived = True
    expense.archived_at = utc_now()
    expense.archive_reason = payload.reason.strip()
    expense.status = ExpenseStatus.CANCELLED
    db.flush()

    reverse_expense_entries(
        db,
        expense=expense,
        reason=expense.archive_reason,
        actor_user_id=membership.user_id,
        include_payment=True,
    )
    if was_paid and expense.total_amount > Decimal("0.00"):
        db.add(
            Transaction(
                business_id=business_id,
                expense_id=expense.id,
                transaction_date=date.today(),
                transaction_type=TransactionType.CREDIT,
                amount=expense.total_amount,
                currency_code="INR",
                category="expense_reversal",
                description=f"Reversal of expense {expense.expense_number or expense.id[:8]}: {expense.archive_reason}",
                reference_number=expense.expense_number,
            )
        )

    vendor = db.get(Vendor, expense.vendor_id) if expense.vendor_id else None
    _sync_expense_gst_record(db, expense=expense, vendor=vendor)

    record_audit_log(
        db,
        action="expense.archived",
        entity_type="expense",
        entity_id=expense.id,
        actor_user_id=membership.user_id,
        business_id=business_id,
        ip_address=get_client_ip(request),
        details={
            "expense_number": expense.expense_number,
            "reason": expense.archive_reason,
            "amount": str(expense.total_amount),
        },
    )
    db.commit()
    db.refresh(expense)
    receipts = _load_receipts_map(db, business_id, [expense.id]).get(expense.id, [])
    return _to_response(expense, vendor.name if vendor else None, receipts)


@router.post(
    "/{expense_id}/receipts",
    response_model=ExpenseReceiptInfo,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a receipt attachment (PDF, PNG, JPG, WEBP up to 10 MB)",
)
async def upload_expense_receipt(
    business_id: str,
    expense_id: str,
    request: Request,
    file: UploadFile = File(...),
    membership: BusinessMember = Depends(require_business_roles(*_WRITE_ROLES)),
    db: Session = Depends(get_db),
) -> ExpenseReceiptInfo:
    expense = db.scalar(
        select(Expense).where(Expense.id == expense_id, Expense.business_id == business_id)
    )
    if expense is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense not found.")

    raw_bytes = await file.read()
    try:
        storage_key, safe_name, size_bytes, checksum = save_receipt_file(
            business_id=business_id,
            original_filename=file.filename or "receipt",
            content_type=(file.content_type or "").lower(),
            data=raw_bytes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    doc = Document(
        business_id=business_id,
        uploaded_by_user_id=membership.user_id,
        entity_type=DocumentEntityType.EXPENSE,
        entity_id=expense.id,
        file_name=safe_name,
        content_type=(file.content_type or "application/octet-stream").lower(),
        file_size_bytes=size_bytes,
        storage_key=storage_key,
        checksum_sha256=checksum,
    )
    db.add(doc)
    db.flush()

    record_audit_log(
        db,
        action="expense.receipt_uploaded",
        entity_type="expense",
        entity_id=expense.id,
        actor_user_id=membership.user_id,
        business_id=business_id,
        ip_address=get_client_ip(request),
        details={"document_id": doc.id, "file_name": safe_name},
    )
    db.commit()
    db.refresh(doc)
    return ExpenseReceiptInfo(
        id=doc.id,
        file_name=doc.file_name,
        content_type=doc.content_type,
        file_size_bytes=doc.file_size_bytes,
        created_at=doc.created_at,
    )


@router.get(
    "/{expense_id}/receipts/{document_id}",
    summary="Download an attached expense receipt securely",
)
def download_expense_receipt(
    business_id: str,
    expense_id: str,
    document_id: str,
    _membership: BusinessMember = Depends(get_business_membership),
    db: Session = Depends(get_db),
) -> Response:
    doc = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.business_id == business_id,
            Document.entity_type == DocumentEntityType.EXPENSE,
            Document.entity_id == expense_id,
        )
    )
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Receipt not found.")

    try:
        path = resolve_receipt_path(doc.storage_key)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if not path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Receipt file is missing.")

    return Response(
        content=path.read_bytes(),
        media_type=doc.content_type,
        headers={
            "Content-Disposition": f'inline; filename="{doc.file_name}"',
            "Cache-Control": "no-store",
        },
    )
