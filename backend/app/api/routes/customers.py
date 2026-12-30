from datetime import date
from decimal import Decimal
import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import (
    get_business_membership,
    get_client_ip,
    require_business_roles,
)
from app.db.session import get_db
from app.models import Business, BusinessMember, Customer, Invoice, Payment
from app.models.enums import BusinessRole, InvoiceStatus
from app.schemas.customer import (
    CustomerCreateRequest,
    CustomerDetailResponse,
    CustomerInvoiceHistoryItem,
    CustomerPaymentHistoryItem,
    CustomerSummaryResponse,
    CustomerUpdateRequest,
)
from app.schemas.payment import CustomerStatementResponse, CustomerStatementRow
from app.services.audit import record_audit_log
from app.services.invoicing import round_money
from app.services.pdf import generate_customer_statement_pdf

router = APIRouter(prefix="/businesses/{business_id}/customers", tags=["Customers"])

_EXCLUDED_BALANCE_STATUSES = {InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED}


def _compute_customer_stats(
    db: Session,
    business_id: str,
    customer_ids: list[str],
) -> dict[str, tuple[int, Decimal, Decimal, Decimal]]:
    """Compute real invoice count, total invoiced, total paid, and outstanding balance per customer."""
    if not customer_ids:
        return {}

    rows = db.execute(
        select(
            Invoice.customer_id,
            Invoice.status,
            func.count(Invoice.id),
            func.coalesce(func.sum(Invoice.total_amount), Decimal("0.00")),
            func.coalesce(func.sum(Invoice.amount_paid), Decimal("0.00")),
        )
        .where(
            Invoice.business_id == business_id,
            Invoice.customer_id.in_(customer_ids),
        )
        .group_by(Invoice.customer_id, Invoice.status)
    ).all()

    stats: dict[str, list[object]] = {
        cid: [0, Decimal("0.00"), Decimal("0.00"), Decimal("0.00")] for cid in customer_ids
    }
    for cid, inv_status, count, sum_total, sum_paid in rows:
        total_d = Decimal(str(sum_total))
        paid_d = Decimal(str(sum_paid))
        stats[cid][0] = int(stats[cid][0]) + int(count)  # type: ignore[arg-type]
        if inv_status not in _EXCLUDED_BALANCE_STATUSES:
            stats[cid][1] = Decimal(str(stats[cid][1])) + total_d
            stats[cid][2] = Decimal(str(stats[cid][2])) + paid_d
            outstanding = max(Decimal("0.00"), total_d - paid_d)
            stats[cid][3] = Decimal(str(stats[cid][3])) + outstanding

    return {
        cid: (
            int(vals[0]),  # type: ignore[arg-type]
            Decimal(str(vals[1])),
            Decimal(str(vals[2])),
            Decimal(str(vals[3])),
        )
        for cid, vals in stats.items()
    }


def _to_summary(
    customer: Customer,
    stats: tuple[int, Decimal, Decimal, Decimal] | None = None,
) -> CustomerSummaryResponse:
    invoice_count, total_invoiced, total_paid, outstanding = stats or (
        0,
        Decimal("0.00"),
        Decimal("0.00"),
        Decimal("0.00"),
    )
    return CustomerSummaryResponse(
        id=customer.id,
        business_id=customer.business_id,
        name=customer.name,
        company_name=customer.company_name,
        email=customer.email,
        phone=customer.phone,
        gstin=customer.gstin,
        pan=customer.pan,
        state_code=customer.state_code,
        billing_address=customer.billing_address,
        shipping_address=customer.shipping_address,
        notes=customer.notes,
        is_active=customer.is_active,
        created_at=customer.created_at,
        updated_at=customer.updated_at,
        invoice_count=invoice_count,
        total_invoiced=total_invoiced,
        total_paid=total_paid,
        outstanding_balance=outstanding,
    )


@router.get(
    "",
    response_model=list[CustomerSummaryResponse],
    summary="List, search, and filter customers scoped strictly to a business",
)
def list_customers(
    business_id: str,
    search: str | None = Query(default=None, max_length=120),
    status_filter: Literal["active", "archived", "all"] = Query(default="active", alias="status"),
    state_code: str | None = Query(default=None, min_length=2, max_length=2),
    has_gstin: bool | None = Query(default=None),
    _membership: BusinessMember = Depends(get_business_membership),
    db: Session = Depends(get_db),
) -> list[CustomerSummaryResponse]:
    query = select(Customer).where(Customer.business_id == business_id)

    if status_filter == "active":
        query = query.where(Customer.is_active.is_(True))
    elif status_filter == "archived":
        query = query.where(Customer.is_active.is_(False))

    if state_code:
        query = query.where(Customer.state_code == state_code.strip())

    if has_gstin is True:
        query = query.where(Customer.gstin.is_not(None))
    elif has_gstin is False:
        query = query.where(Customer.gstin.is_(None))

    if search and search.strip():
        pattern = f"%{search.strip()}%"
        query = query.where(
            or_(
                Customer.name.ilike(pattern),
                Customer.company_name.ilike(pattern),
                Customer.email.ilike(pattern),
                Customer.phone.ilike(pattern),
                Customer.gstin.ilike(pattern),
            )
        )

    customers = db.scalars(query.order_by(Customer.created_at.desc())).all()
    stats_map = _compute_customer_stats(db, business_id, [c.id for c in customers])
    return [_to_summary(c, stats_map.get(c.id)) for c in customers]


@router.post(
    "",
    response_model=CustomerSummaryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a customer record scoped to a business",
)
def create_customer(
    business_id: str,
    payload: CustomerCreateRequest,
    request: Request,
    membership: BusinessMember = Depends(
        require_business_roles(
            BusinessRole.OWNER,
            BusinessRole.ADMIN,
            BusinessRole.ACCOUNTANT,
            BusinessRole.MEMBER,
        )
    ),
    db: Session = Depends(get_db),
) -> CustomerSummaryResponse:
    derived_state = payload.state_code
    if not derived_state and payload.gstin and len(payload.gstin) >= 2:
        derived_state = payload.gstin[:2]

    customer = Customer(
        business_id=business_id,
        name=payload.name,
        company_name=payload.company_name,
        email=payload.email,
        phone=payload.phone,
        gstin=payload.gstin,
        pan=payload.pan,
        state_code=derived_state,
        billing_address=payload.billing_address,
        shipping_address=payload.shipping_address,
        notes=payload.notes,
        is_active=True,
    )
    db.add(customer)
    db.flush()

    record_audit_log(
        db,
        action="customer.created",
        entity_type="customer",
        entity_id=customer.id,
        actor_user_id=membership.user_id,
        business_id=business_id,
        ip_address=get_client_ip(request),
        details={"name": customer.name, "gstin": customer.gstin},
    )
    db.commit()
    db.refresh(customer)
    return _to_summary(customer)


@router.get(
    "/{customer_id}",
    response_model=CustomerDetailResponse,
    summary="Get customer details including real balances and transaction history",
)
def get_customer_detail(
    business_id: str,
    customer_id: str,
    _membership: BusinessMember = Depends(get_business_membership),
    db: Session = Depends(get_db),
) -> CustomerDetailResponse:
    customer = db.scalar(
        select(Customer).where(
            Customer.id == customer_id,
            Customer.business_id == business_id,
        )
    )
    if customer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found.")

    stats_map = _compute_customer_stats(db, business_id, [customer.id])
    summary = _to_summary(customer, stats_map.get(customer.id))

    invoices = db.scalars(
        select(Invoice)
        .where(Invoice.business_id == business_id, Invoice.customer_id == customer.id)
        .order_by(Invoice.issue_date.desc(), Invoice.created_at.desc())
    ).all()

    payments = db.scalars(
        select(Payment)
        .where(
            Payment.business_id == business_id,
            Payment.customer_id == customer.id,
            Payment.is_voided.is_(False),
        )
        .order_by(Payment.payment_date.desc(), Payment.created_at.desc())
    ).all()

    return CustomerDetailResponse(
        **summary.model_dump(),
        invoices=[
            CustomerInvoiceHistoryItem(
                id=inv.id,
                invoice_number=inv.invoice_number,
                status=inv.status,
                issue_date=inv.issue_date,
                due_date=inv.due_date,
                total_amount=inv.total_amount,
                amount_paid=inv.amount_paid,
                balance_due=Decimal("0.00")
                if inv.status in _EXCLUDED_BALANCE_STATUSES
                else max(Decimal("0.00"), inv.total_amount - inv.amount_paid),
            )
            for inv in invoices
        ],
        payments=[
            CustomerPaymentHistoryItem(
                id=pay.id,
                invoice_id=pay.invoice_id,
                direction=pay.direction,
                method=pay.method,
                amount=pay.amount,
                payment_date=pay.payment_date,
                reference_number=pay.receipt_number or pay.reference_number,
            )
            for pay in payments
        ],
    )


@router.patch(
    "/{customer_id}",
    response_model=CustomerSummaryResponse,
    summary="Update customer details",
)
def update_customer(
    business_id: str,
    customer_id: str,
    payload: CustomerUpdateRequest,
    request: Request,
    membership: BusinessMember = Depends(
        require_business_roles(
            BusinessRole.OWNER,
            BusinessRole.ADMIN,
            BusinessRole.ACCOUNTANT,
            BusinessRole.MEMBER,
        )
    ),
    db: Session = Depends(get_db),
) -> CustomerSummaryResponse:
    customer = db.scalar(
        select(Customer).where(
            Customer.id == customer_id,
            Customer.business_id == business_id,
        )
    )
    if customer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found.")

    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        if isinstance(value, str):
            stripped = value.strip()
            value = stripped if stripped else None
        setattr(customer, field, value)

    if updates.get("gstin") and not updates.get("state_code") and not customer.state_code:
        customer.state_code = str(updates["gstin"])[:2]

    if updates:
        record_audit_log(
            db,
            action="customer.updated",
            entity_type="customer",
            entity_id=customer.id,
            actor_user_id=membership.user_id,
            business_id=business_id,
            ip_address=get_client_ip(request),
            details={"fields": sorted(updates.keys())},
        )
        db.commit()
        db.refresh(customer)

    stats_map = _compute_customer_stats(db, business_id, [customer.id])
    return _to_summary(customer, stats_map.get(customer.id))


@router.post(
    "/{customer_id}/archive",
    response_model=CustomerSummaryResponse,
    summary="Archive a customer while preserving financial history",
)
def archive_customer(
    business_id: str,
    customer_id: str,
    request: Request,
    membership: BusinessMember = Depends(
        require_business_roles(
            BusinessRole.OWNER,
            BusinessRole.ADMIN,
            BusinessRole.ACCOUNTANT,
        )
    ),
    db: Session = Depends(get_db),
) -> CustomerSummaryResponse:
    customer = db.scalar(
        select(Customer).where(
            Customer.id == customer_id,
            Customer.business_id == business_id,
        )
    )
    if customer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found.")

    customer.is_active = False
    record_audit_log(
        db,
        action="customer.archived",
        entity_type="customer",
        entity_id=customer.id,
        actor_user_id=membership.user_id,
        business_id=business_id,
        ip_address=get_client_ip(request),
        details={"name": customer.name},
    )
    db.commit()
    db.refresh(customer)

    stats_map = _compute_customer_stats(db, business_id, [customer.id])
    return _to_summary(customer, stats_map.get(customer.id))


@router.post(
    "/{customer_id}/restore",
    response_model=CustomerSummaryResponse,
    summary="Restore an archived customer",
)
def restore_customer(
    business_id: str,
    customer_id: str,
    request: Request,
    membership: BusinessMember = Depends(
        require_business_roles(
            BusinessRole.OWNER,
            BusinessRole.ADMIN,
            BusinessRole.ACCOUNTANT,
        )
    ),
    db: Session = Depends(get_db),
) -> CustomerSummaryResponse:
    customer = db.scalar(
        select(Customer).where(
            Customer.id == customer_id,
            Customer.business_id == business_id,
        )
    )
    if customer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found.")

    customer.is_active = True
    record_audit_log(
        db,
        action="customer.restored",
        entity_type="customer",
        entity_id=customer.id,
        actor_user_id=membership.user_id,
        business_id=business_id,
        ip_address=get_client_ip(request),
        details={"name": customer.name},
    )
    db.commit()
    db.refresh(customer)

    stats_map = _compute_customer_stats(db, business_id, [customer.id])
    return _to_summary(customer, stats_map.get(customer.id))


def _build_customer_statement_data(
    db: Session,
    *,
    business_id: str,
    customer: Customer,
    from_date: date | None,
    to_date: date | None,
) -> CustomerStatementResponse:
    inv_query = select(Invoice).where(
        Invoice.business_id == business_id,
        Invoice.customer_id == customer.id,
        Invoice.status.not_in([InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED]),
    )
    pay_query = select(Payment).where(
        Payment.business_id == business_id,
        Payment.customer_id == customer.id,
        Payment.is_voided.is_(False),
    )
    if from_date:
        inv_query = inv_query.where(Invoice.issue_date >= from_date)
        pay_query = pay_query.where(Payment.payment_date >= from_date)
    if to_date:
        inv_query = inv_query.where(Invoice.issue_date <= to_date)
        pay_query = pay_query.where(Payment.payment_date <= to_date)

    invoices = db.scalars(inv_query).all()
    payments = db.scalars(pay_query).all()

    events: list[tuple[date, int, str, str, Decimal, Decimal]] = []
    for inv in invoices:
        events.append(
            (
                inv.issue_date,
                0,
                inv.invoice_number,
                f"Invoice {inv.invoice_number} ({inv.status.value.replace('_', ' ')})",
                round_money(inv.total_amount),
                Decimal("0.00"),
            )
        )
    for pay in payments:
        ref = pay.receipt_number or pay.reference_number or pay.id[:8]
        events.append(
            (
                pay.payment_date,
                1,
                ref,
                f"Payment {ref} ({pay.method.value.replace('_', ' ').upper()})",
                Decimal("0.00"),
                round_money(pay.amount),
            )
        )

    events.sort(key=lambda item: (item[0], item[1], item[2]))

    running = Decimal("0.00")
    total_invoiced = Decimal("0.00")
    total_paid = Decimal("0.00")
    rows: list[CustomerStatementRow] = []
    for entry_date, sort_rank, ref, desc, debit, credit in events:
        entry_type = "invoice" if sort_rank == 0 else "payment"
        total_invoiced += debit
        total_paid += credit
        running = round_money(running + debit - credit)
        rows.append(
            CustomerStatementRow(
                entry_date=entry_date,
                entry_type=entry_type,
                reference=ref,
                description=desc,
                debit=debit,
                credit=credit,
                running_balance=running,
            )
        )

    return CustomerStatementResponse(
        business_id=business_id,
        customer_id=customer.id,
        customer_name=customer.name,
        customer_gstin=customer.gstin,
        from_date=from_date,
        to_date=to_date,
        total_invoiced=round_money(total_invoiced),
        total_paid=round_money(total_paid),
        outstanding_balance=max(Decimal("0.00"), round_money(total_invoiced - total_paid)),
        rows=rows,
    )


@router.get(
    "/{customer_id}/statement",
    response_model=CustomerStatementResponse,
    summary="Generate customer payment statement from saved invoices and payments",
)
def get_customer_statement(
    business_id: str,
    customer_id: str,
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    _membership: BusinessMember = Depends(get_business_membership),
    db: Session = Depends(get_db),
) -> CustomerStatementResponse:
    customer = db.scalar(
        select(Customer).where(Customer.id == customer_id, Customer.business_id == business_id)
    )
    if customer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found.")
    return _build_customer_statement_data(
        db, business_id=business_id, customer=customer, from_date=from_date, to_date=to_date
    )


@router.get(
    "/{customer_id}/statement/pdf",
    summary="Download customer payment statement PDF",
    responses={200: {"content": {"application/pdf": {}}}},
)
def download_customer_statement_pdf(
    business_id: str,
    customer_id: str,
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    inline: bool = Query(default=False),
    _membership: BusinessMember = Depends(get_business_membership),
    db: Session = Depends(get_db),
) -> Response:
    customer = db.scalar(
        select(Customer).where(Customer.id == customer_id, Customer.business_id == business_id)
    )
    if customer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found.")

    business = db.get(Business, business_id)
    assert business is not None
    statement = _build_customer_statement_data(
        db, business_id=business_id, customer=customer, from_date=from_date, to_date=to_date
    )
    pdf_bytes = generate_customer_statement_pdf(
        business=business,
        customer=customer,
        statement_rows=[r.model_dump() for r in statement.rows],
        total_invoiced=statement.total_invoiced,
        total_paid=statement.total_paid,
        outstanding_balance=statement.outstanding_balance,
        from_date=from_date,
        to_date=to_date,
    )
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", customer.name)
    disposition = "inline" if inline else "attachment"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'{disposition}; filename="Statement_{safe_name}.pdf"',
            "Cache-Control": "no-store",
        },
    )
