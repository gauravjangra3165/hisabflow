from datetime import date
from decimal import Decimal
import re

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import (
    get_business_membership,
    get_client_ip,
    require_business_roles,
)
from app.core.security import utc_now
from app.db.session import get_db
from app.models import Business, BusinessMember, Customer, Invoice, Payment, Transaction
from app.models.enums import (
    BusinessRole,
    InvoiceStatus,
    PaymentDirection,
    PaymentMethod,
    TransactionType,
)
from app.schemas.payment import (
    OutstandingInvoiceItem,
    PaymentCreateRequest,
    PaymentDashboardSummary,
    PaymentResponse,
    VoidPaymentRequest,
)
from app.services.accounting import (
    post_payment_receipt,
    reverse_payment_entries,
)
from app.services.audit import record_audit_log
from app.services.invoicing import round_money
from app.services.payments import (
    PAYABLE_INVOICE_STATUSES,
    generate_next_receipt_number,
    get_invoice_paid_total,
    is_invoice_overdue,
    recalculate_invoice_payment_state,
)
from app.services.pdf import generate_payment_receipt_pdf

router = APIRouter(prefix="/businesses/{business_id}/payments", tags=["Payments"])

_WRITE_ROLES = (
    BusinessRole.OWNER,
    BusinessRole.ADMIN,
    BusinessRole.ACCOUNTANT,
    BusinessRole.MEMBER,
)
_VOID_ROLES = (
    BusinessRole.OWNER,
    BusinessRole.ADMIN,
    BusinessRole.ACCOUNTANT,
)


def _to_payment_response(
    payment: Payment,
    invoice: Invoice | None,
    customer: Customer | None,
) -> PaymentResponse:
    balance_due: Decimal | None = None
    if invoice is not None:
        balance_due = (
            Decimal("0.00")
            if invoice.status in {InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED}
            else max(Decimal("0.00"), round_money(invoice.total_amount - invoice.amount_paid))
        )

    return PaymentResponse(
        id=payment.id,
        business_id=payment.business_id,
        receipt_number=payment.receipt_number,
        invoice_id=payment.invoice_id,
        invoice_number=invoice.invoice_number if invoice else None,
        invoice_status=invoice.status if invoice else None,
        invoice_total=invoice.total_amount if invoice else None,
        invoice_balance_due=balance_due,
        customer_id=payment.customer_id,
        customer_name=customer.name if customer else None,
        direction=payment.direction,
        method=payment.method,
        amount=payment.amount,
        currency_code=payment.currency_code,
        payment_date=payment.payment_date,
        reference_number=payment.reference_number,
        notes=payment.notes,
        is_voided=payment.is_voided,
        voided_at=payment.voided_at,
        void_reason=payment.void_reason,
        created_at=payment.created_at,
    )


@router.get(
    "/summary",
    response_model=PaymentDashboardSummary,
    summary="Payment KPI summary with outstanding and overdue invoices",
)
def get_payments_summary(
    business_id: str,
    _membership: BusinessMember = Depends(get_business_membership),
    db: Session = Depends(get_db),
) -> PaymentDashboardSummary:
    today = date.today()

    collected = db.scalar(
        select(func.coalesce(func.sum(Payment.amount), Decimal("0.00"))).where(
            Payment.business_id == business_id,
            Payment.direction == PaymentDirection.INCOMING,
            Payment.is_voided.is_(False),
        )
    )
    payment_count = db.scalar(
        select(func.count(Payment.id)).where(
            Payment.business_id == business_id,
            Payment.direction == PaymentDirection.INCOMING,
            Payment.is_voided.is_(False),
        )
    )

    invoice_rows = db.execute(
        select(Invoice, Customer)
        .join(Customer, Customer.id == Invoice.customer_id)
        .where(
            Invoice.business_id == business_id,
            Invoice.status.in_(
                [
                    InvoiceStatus.SENT,
                    InvoiceStatus.PARTIALLY_PAID,
                    InvoiceStatus.OVERDUE,
                ]
            ),
        )
        .order_by(Invoice.due_date.asc().nulls_last(), Invoice.issue_date.asc())
    ).all()

    outstanding_items: list[OutstandingInvoiceItem] = []
    overdue_items: list[OutstandingInvoiceItem] = []
    total_outstanding = Decimal("0.00")
    overdue_amount = Decimal("0.00")

    for inv, cust in invoice_rows:
        balance = max(Decimal("0.00"), round_money(inv.total_amount - inv.amount_paid))
        if balance <= Decimal("0.00"):
            continue
        overdue = is_invoice_overdue(inv, as_of_date=today)
        days_overdue = (today - inv.due_date).days if (overdue and inv.due_date and inv.due_date < today) else 0

        item = OutstandingInvoiceItem(
            id=inv.id,
            invoice_number=inv.invoice_number,
            customer_id=cust.id,
            customer_name=cust.name,
            customer_phone=cust.phone,
            status=InvoiceStatus.OVERDUE if overdue else inv.status,
            issue_date=inv.issue_date,
            due_date=inv.due_date,
            total_amount=inv.total_amount,
            amount_paid=inv.amount_paid,
            balance_due=balance,
            is_overdue=overdue,
            days_overdue=days_overdue,
        )
        outstanding_items.append(item)
        total_outstanding += balance
        if overdue:
            overdue_items.append(item)
            overdue_amount += balance

    return PaymentDashboardSummary(
        total_collected=round_money(Decimal(str(collected or "0.00"))),
        total_outstanding=round_money(total_outstanding),
        overdue_amount=round_money(overdue_amount),
        overdue_count=len(overdue_items),
        outstanding_count=len(outstanding_items),
        payment_count=int(payment_count or 0),
        outstanding_invoices=outstanding_items,
        overdue_invoices=overdue_items,
    )


@router.get(
    "",
    response_model=list[PaymentResponse],
    summary="List, search, and filter payment records scoped strictly to a business",
)
def list_payments(
    business_id: str,
    search: str | None = Query(default=None, max_length=120),
    method: PaymentMethod | None = Query(default=None),
    customer_id: str | None = Query(default=None, max_length=36),
    invoice_id: str | None = Query(default=None, max_length=36),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    include_voided: bool = Query(default=False),
    _membership: BusinessMember = Depends(get_business_membership),
    db: Session = Depends(get_db),
) -> list[PaymentResponse]:
    query = (
        select(Payment, Invoice, Customer)
        .outerjoin(Invoice, Invoice.id == Payment.invoice_id)
        .outerjoin(Customer, Customer.id == Payment.customer_id)
        .where(Payment.business_id == business_id)
    )

    if not include_voided:
        query = query.where(Payment.is_voided.is_(False))
    if method is not None:
        query = query.where(Payment.method == method)
    if customer_id:
        query = query.where(Payment.customer_id == customer_id)
    if invoice_id:
        query = query.where(Payment.invoice_id == invoice_id)
    if from_date:
        query = query.where(Payment.payment_date >= from_date)
    if to_date:
        query = query.where(Payment.payment_date <= to_date)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        query = query.where(
            or_(
                Payment.receipt_number.ilike(pattern),
                Payment.reference_number.ilike(pattern),
                Invoice.invoice_number.ilike(pattern),
                Customer.name.ilike(pattern),
            )
        )

    rows = db.execute(query.order_by(Payment.payment_date.desc(), Payment.created_at.desc())).all()
    return [_to_payment_response(pay, inv, cust) for pay, inv, cust in rows]


@router.post(
    "",
    response_model=PaymentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record a partial or full payment against an invoice inside a DB transaction",
)
def record_payment(
    business_id: str,
    payload: PaymentCreateRequest,
    request: Request,
    membership: BusinessMember = Depends(require_business_roles(*_WRITE_ROLES)),
    db: Session = Depends(get_db),
) -> PaymentResponse:
    amount = round_money(payload.amount)
    if amount <= Decimal("0.00"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Payment amount must be greater than zero.",
        )

    # Duplicate guard 1: Idempotency key uniqueness per business
    if payload.idempotency_key:
        existing_idem = db.scalar(
            select(Payment.id).where(
                Payment.business_id == business_id,
                Payment.idempotency_key == payload.idempotency_key,
            )
        )
        if existing_idem is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Duplicate payment request detected (idempotency key already used).",
            )

    invoice = db.scalar(
        select(Invoice).where(
            Invoice.id == payload.invoice_id,
            Invoice.business_id == business_id,
        )
    )
    if invoice is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invoice not found in this business.",
        )

    if invoice.status == InvoiceStatus.DRAFT:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot record a payment on a draft invoice. Mark it as sent first.",
        )
    if invoice.status == InvoiceStatus.CANCELLED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot record a payment on a cancelled invoice.",
        )
    if invoice.status == InvoiceStatus.PAID:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This invoice is already fully paid.",
        )
    if invoice.status not in PAYABLE_INVOICE_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Invoice with status '{invoice.status.value}' cannot accept payments.",
        )

    # Duplicate guard 2: Same reference number on same invoice (non-voided)
    if payload.reference_number:
        dup_ref = db.scalar(
            select(Payment.id).where(
                Payment.business_id == business_id,
                Payment.invoice_id == invoice.id,
                Payment.reference_number == payload.reference_number,
                Payment.is_voided.is_(False),
            )
        )
        if dup_ref is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"A payment with reference '{payload.reference_number}' "
                    f"is already recorded for invoice {invoice.invoice_number}."
                ),
            )

    # Compute exact outstanding balance strictly from saved non-voided payments
    already_paid = get_invoice_paid_total(db, business_id, invoice.id)
    outstanding = max(Decimal("0.00"), round_money(invoice.total_amount - already_paid))

    if amount > outstanding:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Payment amount (INR {amount:.2f}) exceeds the remaining "
                f"invoice balance (INR {outstanding:.2f})."
            ),
        )

    receipt_number = generate_next_receipt_number(db, business_id, payload.payment_date)

    payment = Payment(
        business_id=business_id,
        invoice_id=invoice.id,
        customer_id=invoice.customer_id,
        recorded_by_user_id=membership.user_id,
        receipt_number=receipt_number,
        idempotency_key=payload.idempotency_key,
        direction=PaymentDirection.INCOMING,
        method=payload.method,
        amount=amount,
        currency_code=invoice.currency_code or "INR",
        payment_date=payload.payment_date,
        reference_number=payload.reference_number,
        notes=payload.notes,
        is_voided=False,
    )
    db.add(payment)
    db.flush()

    # Create linked cash-flow Transaction record
    db.add(
        Transaction(
            business_id=business_id,
            payment_id=payment.id,
            transaction_date=payload.payment_date,
            transaction_type=TransactionType.CREDIT,
            amount=amount,
            currency_code=payment.currency_code,
            category="invoice_payment",
            description=f"Payment {receipt_number} for {invoice.invoice_number}",
            reference_number=payload.reference_number or receipt_number,
        )
    )

    old_status, new_status, new_paid, balance_due = recalculate_invoice_payment_state(
        db, invoice
    )
    post_payment_receipt(
        db, payment=payment, invoice=invoice, actor_user_id=membership.user_id
    )

    record_audit_log(
        db,
        action="payment.recorded",
        entity_type="payment",
        entity_id=payment.id,
        actor_user_id=membership.user_id,
        business_id=business_id,
        ip_address=get_client_ip(request),
        details={
            "receipt_number": receipt_number,
            "invoice_id": invoice.id,
            "invoice_number": invoice.invoice_number,
            "amount": str(amount),
            "method": payload.method.value,
            "remaining_balance": str(balance_due),
        },
    )
    if old_status != new_status:
        record_audit_log(
            db,
            action="invoice.status_changed",
            entity_type="invoice",
            entity_id=invoice.id,
            actor_user_id=membership.user_id,
            business_id=business_id,
            ip_address=get_client_ip(request),
            details={
                "invoice_number": invoice.invoice_number,
                "from": old_status.value,
                "to": new_status.value,
                "trigger": f"payment:{receipt_number}",
                "amount_paid": str(new_paid),
            },
        )

    db.commit()
    db.refresh(payment)
    db.refresh(invoice)
    customer = db.get(Customer, invoice.customer_id)
    return _to_payment_response(payment, invoice, customer)


@router.get(
    "/{payment_id}",
    response_model=PaymentResponse,
    summary="Get a single payment record",
)
def get_payment(
    business_id: str,
    payment_id: str,
    _membership: BusinessMember = Depends(get_business_membership),
    db: Session = Depends(get_db),
) -> PaymentResponse:
    payment = db.scalar(
        select(Payment).where(
            Payment.id == payment_id,
            Payment.business_id == business_id,
        )
    )
    if payment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found.")

    invoice = db.get(Invoice, payment.invoice_id) if payment.invoice_id else None
    customer = db.get(Customer, payment.customer_id) if payment.customer_id else None
    return _to_payment_response(payment, invoice, customer)


@router.post(
    "/{payment_id}/void",
    response_model=PaymentResponse,
    summary="Void (reverse) a payment with mandatory audit reason and recalculate invoice balance",
)
def void_payment(
    business_id: str,
    payment_id: str,
    payload: VoidPaymentRequest,
    request: Request,
    membership: BusinessMember = Depends(require_business_roles(*_VOID_ROLES)),
    db: Session = Depends(get_db),
) -> PaymentResponse:
    payment = db.scalar(
        select(Payment).where(
            Payment.id == payment_id,
            Payment.business_id == business_id,
        )
    )
    if payment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found.")

    if payment.is_voided:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Payment has already been voided.",
        )

    payment.is_voided = True
    payment.voided_at = utc_now()
    payment.void_reason = payload.reason
    db.flush()

    # Compensating reversal transaction to preserve cash-flow audit trail
    db.add(
        Transaction(
            business_id=business_id,
            payment_id=payment.id,
            transaction_date=date.today(),
            transaction_type=TransactionType.DEBIT,
            amount=payment.amount,
            currency_code=payment.currency_code,
            category="payment_reversal",
            description=f"Reversal of {payment.receipt_number or payment.id[:8]}: {payload.reason}",
            reference_number=payment.receipt_number,
        )
    )
    reverse_payment_entries(
        db, payment=payment, reason=payload.reason, actor_user_id=membership.user_id
    )

    invoice: Invoice | None = None
    if payment.invoice_id:
        invoice = db.get(Invoice, payment.invoice_id)
        if invoice is not None:
            old_status, new_status, new_paid, _balance = recalculate_invoice_payment_state(
                db, invoice
            )
            if old_status != new_status:
                record_audit_log(
                    db,
                    action="invoice.status_changed",
                    entity_type="invoice",
                    entity_id=invoice.id,
                    actor_user_id=membership.user_id,
                    business_id=business_id,
                    ip_address=get_client_ip(request),
                    details={
                        "invoice_number": invoice.invoice_number,
                        "from": old_status.value,
                        "to": new_status.value,
                        "trigger": f"void:{payment.receipt_number or payment.id}",
                        "amount_paid": str(new_paid),
                    },
                )

    record_audit_log(
        db,
        action="payment.voided",
        entity_type="payment",
        entity_id=payment.id,
        actor_user_id=membership.user_id,
        business_id=business_id,
        ip_address=get_client_ip(request),
        details={
            "receipt_number": payment.receipt_number,
            "amount": str(payment.amount),
            "reason": payload.reason,
        },
    )
    db.commit()
    db.refresh(payment)
    if invoice is not None:
        db.refresh(invoice)
    customer = db.get(Customer, payment.customer_id) if payment.customer_id else None
    return _to_payment_response(payment, invoice, customer)


@router.delete(
    "/{payment_id}",
    summary="Hard deletion of payments is blocked to preserve financial audit trail",
)
def delete_payment_blocked(
    business_id: str,
    payment_id: str,
    _membership: BusinessMember = Depends(require_business_roles(*_VOID_ROLES)),
) -> None:
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=(
            "Payment records cannot be hard-deleted. Use POST /payments/{payment_id}/void "
            "with a reason to reverse the payment while preserving the audit trail."
        ),
    )


@router.get(
    "/{payment_id}/receipt/pdf",
    summary="Download or preview payment receipt PDF",
    responses={200: {"content": {"application/pdf": {}}}},
)
def download_payment_receipt_pdf(
    business_id: str,
    payment_id: str,
    inline: bool = Query(default=False),
    _membership: BusinessMember = Depends(get_business_membership),
    db: Session = Depends(get_db),
) -> Response:
    payment = db.scalar(
        select(Payment).where(
            Payment.id == payment_id,
            Payment.business_id == business_id,
        )
    )
    if payment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found.")

    business = db.get(Business, business_id)
    assert business is not None
    invoice = db.get(Invoice, payment.invoice_id) if payment.invoice_id else None
    customer = db.get(Customer, payment.customer_id) if payment.customer_id else None

    pdf_bytes = generate_payment_receipt_pdf(
        payment=payment,
        invoice=invoice,
        business=business,
        customer=customer,
    )
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", payment.receipt_number or payment.id[:8])
    disposition = "inline" if inline else "attachment"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'{disposition}; filename="{safe_name}.pdf"',
            "Cache-Control": "no-store",
        },
    )
