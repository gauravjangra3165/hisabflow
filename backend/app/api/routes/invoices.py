from decimal import Decimal
import re

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import (
    get_business_membership,
    get_client_ip,
    require_business_roles,
)
from app.db.session import get_db
from app.models import (
    AuditLog,
    Business,
    BusinessMember,
    Customer,
    GSTRecord,
    Invoice,
    InvoiceItem,
    Payment,
)
from app.models.enums import BusinessRole, GSTRecordType, InvoiceStatus
from app.schemas.auth import MessageResponse
from app.schemas.payment import WhatsAppReminderResponse
from app.schemas.invoice import (
    InvoiceAuditEntry,
    InvoiceBusinessSnapshot,
    InvoiceCreateRequest,
    InvoiceCustomerSnapshot,
    InvoiceDetailResponse,
    InvoiceItemResponse,
    InvoiceListItemResponse,
    InvoiceStatusUpdateRequest,
    InvoiceUpdateRequest,
    NextInvoiceNumberResponse,
)
from app.services.accounting import (
    post_invoice_finalization,
    reverse_invoice_entries,
)
from app.services.audit import record_audit_log
from app.services.invoicing import (
    ALLOWED_STATUS_TRANSITIONS,
    EDITABLE_INVOICE_STATUSES,
    LineItemInput,
    calculate_invoice_totals,
    generate_next_invoice_number,
    resolve_place_of_supply,
)
from app.services.pdf import generate_invoice_pdf
from app.services.whatsapp import build_whatsapp_reminder

router = APIRouter(prefix="/businesses/{business_id}/invoices", tags=["Invoices"])

_WRITE_ROLES = (
    BusinessRole.OWNER,
    BusinessRole.ADMIN,
    BusinessRole.ACCOUNTANT,
    BusinessRole.MEMBER,
)


def _sync_gst_record(
    db: Session,
    *,
    invoice: Invoice,
    customer: Customer,
) -> None:
    """Create or update outward supply GSTRecord when an invoice is finalized (sent)."""
    existing = db.scalar(
        select(GSTRecord).where(
            GSTRecord.business_id == invoice.business_id,
            GSTRecord.invoice_id == invoice.id,
        )
    )
    if invoice.status == InvoiceStatus.CANCELLED:
        if existing is not None:
            db.delete(existing)
        return

    if invoice.status == InvoiceStatus.DRAFT:
        return

    taxable_value = max(Decimal("0.00"), invoice.subtotal - invoice.discount_amount)
    filing_period = invoice.issue_date.strftime("%Y-%m")

    if existing is None:
        db.add(
            GSTRecord(
                business_id=invoice.business_id,
                invoice_id=invoice.id,
                record_type=GSTRecordType.OUTWARD_SUPPLY,
                filing_period=filing_period,
                record_date=invoice.issue_date,
                counterparty_gstin=customer.gstin,
                place_of_supply=invoice.place_of_supply,
                taxable_value=taxable_value,
                cgst_amount=invoice.cgst_amount,
                sgst_amount=invoice.sgst_amount,
                igst_amount=invoice.igst_amount,
            )
        )
    else:
        existing.filing_period = filing_period
        existing.record_date = invoice.issue_date
        existing.counterparty_gstin = customer.gstin
        existing.place_of_supply = invoice.place_of_supply
        existing.taxable_value = taxable_value
        existing.cgst_amount = invoice.cgst_amount
        existing.sgst_amount = invoice.sgst_amount
        existing.igst_amount = invoice.igst_amount


def _build_detail_response(
    db: Session,
    *,
    invoice: Invoice,
    business: Business,
    customer: Customer,
) -> InvoiceDetailResponse:
    balance_due = (
        Decimal("0.00")
        if invoice.status in {InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED}
        else max(Decimal("0.00"), invoice.total_amount - invoice.amount_paid)
    )
    audit_logs = db.scalars(
        select(AuditLog)
        .where(
            AuditLog.business_id == invoice.business_id,
            AuditLog.entity_type == "invoice",
            AuditLog.entity_id == invoice.id,
        )
        .order_by(AuditLog.created_at.desc())
        .limit(50)
    ).all()

    return InvoiceDetailResponse(
        id=invoice.id,
        business_id=invoice.business_id,
        customer_id=customer.id,
        customer_name=customer.name,
        customer_gstin=customer.gstin,
        invoice_number=invoice.invoice_number,
        status=invoice.status,
        issue_date=invoice.issue_date,
        due_date=invoice.due_date,
        currency_code=invoice.currency_code,
        subtotal=invoice.subtotal,
        discount_amount=invoice.discount_amount,
        tax_amount=invoice.tax_amount,
        cgst_amount=invoice.cgst_amount,
        sgst_amount=invoice.sgst_amount,
        igst_amount=invoice.igst_amount,
        total_amount=invoice.total_amount,
        amount_paid=invoice.amount_paid,
        balance_due=balance_due,
        place_of_supply=invoice.place_of_supply,
        is_inter_state=invoice.igst_amount > Decimal("0.00"),
        notes=invoice.notes,
        terms=invoice.terms,
        created_at=invoice.created_at,
        updated_at=invoice.updated_at,
        items=[InvoiceItemResponse.model_validate(item) for item in invoice.items],
        customer=InvoiceCustomerSnapshot(
            id=customer.id,
            name=customer.name,
            company_name=customer.company_name,
            email=customer.email,
            phone=customer.phone,
            gstin=customer.gstin,
            state_code=customer.state_code,
            billing_address=customer.billing_address,
        ),
        business=InvoiceBusinessSnapshot(
            id=business.id,
            name=business.name,
            legal_name=business.legal_name,
            gstin=business.gstin,
            state_code=business.state_code,
            address=business.address,
            city=business.city,
            pincode=business.pincode,
            email=business.email,
            phone=business.phone,
        ),
        audit_history=[
            InvoiceAuditEntry(
                id=entry.id,
                action=entry.action,
                details=entry.details,
                created_at=entry.created_at,
            )
            for entry in audit_logs
        ],
    )


@router.get(
    "/next-number",
    response_model=NextInvoiceNumberResponse,
    summary="Suggest next unique sequential invoice number for this business",
)
def get_next_invoice_number(
    business_id: str,
    _membership: BusinessMember = Depends(get_business_membership),
    db: Session = Depends(get_db),
) -> NextInvoiceNumberResponse:
    return NextInvoiceNumberResponse(
        invoice_number=generate_next_invoice_number(db, business_id)
    )


@router.get(
    "",
    response_model=list[InvoiceListItemResponse],
    summary="List, search, and filter invoices scoped strictly to a business",
)
def list_invoices(
    business_id: str,
    search: str | None = Query(default=None, max_length=120),
    status_filter: InvoiceStatus | None = Query(default=None, alias="status"),
    customer_id: str | None = Query(default=None, max_length=36),
    _membership: BusinessMember = Depends(get_business_membership),
    db: Session = Depends(get_db),
) -> list[InvoiceListItemResponse]:
    query = (
        select(Invoice, Customer)
        .join(Customer, Customer.id == Invoice.customer_id)
        .where(Invoice.business_id == business_id)
    )

    if status_filter is not None:
        query = query.where(Invoice.status == status_filter)
    if customer_id:
        query = query.where(Invoice.customer_id == customer_id)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        query = query.where(
            or_(
                Invoice.invoice_number.ilike(pattern),
                Customer.name.ilike(pattern),
                Customer.company_name.ilike(pattern),
            )
        )

    rows = db.execute(query.order_by(Invoice.issue_date.desc(), Invoice.created_at.desc())).all()
    return [
        InvoiceListItemResponse(
            id=inv.id,
            business_id=inv.business_id,
            customer_id=cust.id,
            customer_name=cust.name,
            customer_gstin=cust.gstin,
            invoice_number=inv.invoice_number,
            status=inv.status,
            issue_date=inv.issue_date,
            due_date=inv.due_date,
            currency_code=inv.currency_code,
            subtotal=inv.subtotal,
            discount_amount=inv.discount_amount,
            tax_amount=inv.tax_amount,
            cgst_amount=inv.cgst_amount,
            sgst_amount=inv.sgst_amount,
            igst_amount=inv.igst_amount,
            total_amount=inv.total_amount,
            amount_paid=inv.amount_paid,
            balance_due=Decimal("0.00")
            if inv.status in {InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED}
            else max(Decimal("0.00"), inv.total_amount - inv.amount_paid),
            created_at=inv.created_at,
        )
        for inv, cust in rows
    ]


@router.post(
    "",
    response_model=InvoiceDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an invoice with authoritative backend Decimal and GST calculations",
)
def create_invoice(
    business_id: str,
    payload: InvoiceCreateRequest,
    request: Request,
    membership: BusinessMember = Depends(require_business_roles(*_WRITE_ROLES)),
    db: Session = Depends(get_db),
) -> InvoiceDetailResponse:
    business = db.get(Business, business_id)
    if business is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Business not found.")

    customer = db.scalar(
        select(Customer).where(
            Customer.id == payload.customer_id,
            Customer.business_id == business_id,
        )
    )
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Selected customer was not found in this business.",
        )

    if payload.due_date and payload.due_date < payload.issue_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Due date cannot be earlier than the issue date.",
        )

    invoice_number = (
        payload.invoice_number
        if payload.invoice_number
        else generate_next_invoice_number(db, business_id, payload.issue_date)
    )
    dup = db.scalar(
        select(Invoice.id).where(
            Invoice.business_id == business_id,
            Invoice.invoice_number == invoice_number,
        )
    )
    if dup is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Invoice number '{invoice_number}' already exists in this business.",
        )

    place_of_supply, is_inter_state = resolve_place_of_supply(
        business, customer, payload.place_of_supply
    )
    try:
        calc = calculate_invoice_totals(
            items=[
                LineItemInput(
                    description=item.description,
                    hsn_sac_code=item.hsn_sac_code,
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                    discount_amount=item.discount_amount,
                    tax_rate=item.tax_rate,
                )
                for item in payload.items
            ],
            invoice_discount=payload.discount_amount,
            is_inter_state=is_inter_state,
            place_of_supply=place_of_supply,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    invoice = Invoice(
        business_id=business_id,
        customer_id=customer.id,
        created_by_user_id=membership.user_id,
        invoice_number=invoice_number,
        status=payload.status,
        issue_date=payload.issue_date,
        due_date=payload.due_date,
        currency_code=business.currency_code or "INR",
        subtotal=calc.subtotal,
        discount_amount=calc.discount_amount,
        tax_amount=calc.tax_amount,
        cgst_amount=calc.cgst_amount,
        sgst_amount=calc.sgst_amount,
        igst_amount=calc.igst_amount,
        total_amount=calc.total_amount,
        amount_paid=Decimal("0.00"),
        place_of_supply=calc.place_of_supply,
        notes=payload.notes,
        terms=payload.terms,
    )
    db.add(invoice)
    db.flush()

    for line in calc.items:
        db.add(
            InvoiceItem(
                business_id=business_id,
                invoice_id=invoice.id,
                description=line.description,
                hsn_sac_code=line.hsn_sac_code,
                quantity=line.quantity,
                unit_price=line.unit_price,
                discount_amount=line.discount_amount,
                tax_rate=line.tax_rate,
                tax_amount=line.tax_amount,
                line_total=line.line_total,
            )
        )

    _sync_gst_record(db, invoice=invoice, customer=customer)
    if invoice.status != InvoiceStatus.DRAFT:
        post_invoice_finalization(db, invoice=invoice, actor_user_id=membership.user_id)

    record_audit_log(
        db,
        action="invoice.created",
        entity_type="invoice",
        entity_id=invoice.id,
        actor_user_id=membership.user_id,
        business_id=business_id,
        ip_address=get_client_ip(request),
        details={
            "invoice_number": invoice.invoice_number,
            "status": invoice.status.value,
            "total_amount": str(invoice.total_amount),
        },
    )
    db.commit()

    loaded = db.scalar(
        select(Invoice)
        .options(selectinload(Invoice.items))
        .where(Invoice.id == invoice.id)
    )
    assert loaded is not None
    return _build_detail_response(db, invoice=loaded, business=business, customer=customer)


@router.get(
    "/{invoice_id}",
    response_model=InvoiceDetailResponse,
    summary="Get full invoice details, line items, and audit history",
)
def get_invoice(
    business_id: str,
    invoice_id: str,
    _membership: BusinessMember = Depends(get_business_membership),
    db: Session = Depends(get_db),
) -> InvoiceDetailResponse:
    invoice = db.scalar(
        select(Invoice)
        .options(selectinload(Invoice.items))
        .where(Invoice.id == invoice_id, Invoice.business_id == business_id)
    )
    if invoice is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found.")

    business = db.get(Business, business_id)
    customer = db.get(Customer, invoice.customer_id)
    assert business is not None and customer is not None
    return _build_detail_response(db, invoice=invoice, business=business, customer=customer)


@router.patch(
    "/{invoice_id}",
    response_model=InvoiceDetailResponse,
    summary="Edit a draft invoice (finalized invoices cannot be modified)",
)
def update_invoice(
    business_id: str,
    invoice_id: str,
    payload: InvoiceUpdateRequest,
    request: Request,
    membership: BusinessMember = Depends(require_business_roles(*_WRITE_ROLES)),
    db: Session = Depends(get_db),
) -> InvoiceDetailResponse:
    invoice = db.scalar(
        select(Invoice)
        .options(selectinload(Invoice.items))
        .where(Invoice.id == invoice_id, Invoice.business_id == business_id)
    )
    if invoice is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found.")

    if invoice.status not in EDITABLE_INVOICE_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Finalized invoices with status '{invoice.status.value}' cannot be modified.",
        )

    business = db.get(Business, business_id)
    assert business is not None

    customer_id = payload.customer_id or invoice.customer_id
    customer = db.scalar(
        select(Customer).where(
            Customer.id == customer_id,
            Customer.business_id == business_id,
        )
    )
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Selected customer was not found in this business.",
        )

    if payload.invoice_number and payload.invoice_number != invoice.invoice_number:
        dup = db.scalar(
            select(Invoice.id).where(
                Invoice.business_id == business_id,
                Invoice.invoice_number == payload.invoice_number,
                Invoice.id != invoice.id,
            )
        )
        if dup is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Invoice number '{payload.invoice_number}' already exists in this business.",
            )
        invoice.invoice_number = payload.invoice_number

    new_issue = payload.issue_date or invoice.issue_date
    new_due = payload.due_date if "due_date" in payload.model_fields_set else invoice.due_date
    if new_due and new_due < new_issue:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Due date cannot be earlier than the issue date.",
        )

    invoice.customer_id = customer.id
    invoice.issue_date = new_issue
    invoice.due_date = new_due
    if "notes" in payload.model_fields_set:
        invoice.notes = payload.notes
    if "terms" in payload.model_fields_set:
        invoice.terms = payload.terms

    # Always recalculate server-side whenever items, discount, customer, or place_of_supply change.
    recalc_needed = (
        payload.items is not None
        or payload.discount_amount is not None
        or payload.place_of_supply is not None
        or payload.customer_id is not None
    )
    if recalc_needed:
        line_inputs = (
            [
                LineItemInput(
                    description=item.description,
                    hsn_sac_code=item.hsn_sac_code,
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                    discount_amount=item.discount_amount,
                    tax_rate=item.tax_rate,
                )
                for item in payload.items
            ]
            if payload.items is not None
            else [
                LineItemInput(
                    description=item.description,
                    hsn_sac_code=item.hsn_sac_code,
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                    discount_amount=item.discount_amount,
                    tax_rate=item.tax_rate,
                )
                for item in invoice.items
            ]
        )

        # Preserve prior invoice-level discount if caller only changed items and didn't pass discount_amount.
        if payload.discount_amount is not None:
            invoice_discount = payload.discount_amount
        else:
            existing_line_disc = sum((i.discount_amount for i in line_inputs), Decimal("0.00"))
            invoice_discount = max(Decimal("0.00"), invoice.discount_amount - existing_line_disc)

        explicit_pos = (
            payload.place_of_supply
            if "place_of_supply" in payload.model_fields_set
            else invoice.place_of_supply
        )
        pos, is_inter_state = resolve_place_of_supply(business, customer, explicit_pos)
        try:
            calc = calculate_invoice_totals(
                items=line_inputs,
                invoice_discount=invoice_discount,
                is_inter_state=is_inter_state,
                place_of_supply=pos,
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

        invoice.subtotal = calc.subtotal
        invoice.discount_amount = calc.discount_amount
        invoice.tax_amount = calc.tax_amount
        invoice.cgst_amount = calc.cgst_amount
        invoice.sgst_amount = calc.sgst_amount
        invoice.igst_amount = calc.igst_amount
        invoice.total_amount = calc.total_amount
        invoice.place_of_supply = calc.place_of_supply

        if payload.items is not None:
            invoice.items.clear()
            db.flush()
            for line in calc.items:
                invoice.items.append(
                    InvoiceItem(
                        business_id=business_id,
                        invoice_id=invoice.id,
                        description=line.description,
                        hsn_sac_code=line.hsn_sac_code,
                        quantity=line.quantity,
                        unit_price=line.unit_price,
                        discount_amount=line.discount_amount,
                        tax_rate=line.tax_rate,
                        tax_amount=line.tax_amount,
                        line_total=line.line_total,
                    )
                )

    record_audit_log(
        db,
        action="invoice.updated",
        entity_type="invoice",
        entity_id=invoice.id,
        actor_user_id=membership.user_id,
        business_id=business_id,
        ip_address=get_client_ip(request),
        details={
            "invoice_number": invoice.invoice_number,
            "total_amount": str(invoice.total_amount),
        },
    )
    db.commit()

    loaded = db.scalar(
        select(Invoice)
        .options(selectinload(Invoice.items))
        .where(Invoice.id == invoice.id)
    )
    assert loaded is not None
    return _build_detail_response(db, invoice=loaded, business=business, customer=customer)


@router.post(
    "/{invoice_id}/status",
    response_model=InvoiceDetailResponse,
    summary="Transition invoice status following strict lifecycle rules",
)
def transition_invoice_status(
    business_id: str,
    invoice_id: str,
    payload: InvoiceStatusUpdateRequest,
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
) -> InvoiceDetailResponse:
    invoice = db.scalar(
        select(Invoice)
        .options(selectinload(Invoice.items))
        .where(Invoice.id == invoice_id, Invoice.business_id == business_id)
    )
    if invoice is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found.")

    if payload.status == invoice.status:
        business = db.get(Business, business_id)
        customer = db.get(Customer, invoice.customer_id)
        assert business is not None and customer is not None
        return _build_detail_response(db, invoice=invoice, business=business, customer=customer)

    allowed_next = ALLOWED_STATUS_TRANSITIONS.get(invoice.status, set())
    if payload.status not in allowed_next:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Cannot change invoice status from '{invoice.status.value}' "
                f"to '{payload.status.value}'."
            ),
        )

    old_status = invoice.status
    if payload.status == InvoiceStatus.CANCELLED:
        active_paid = db.scalar(
            select(Payment.id).where(
                Payment.business_id == business_id,
                Payment.invoice_id == invoice.id,
                Payment.is_voided.is_(False),
            )
        )
        if active_paid is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot cancel an invoice with active recorded payments. Void payments first.",
            )

    invoice.status = payload.status
    if payload.status == InvoiceStatus.PAID:
        invoice.amount_paid = invoice.total_amount

    business = db.get(Business, business_id)
    customer = db.get(Customer, invoice.customer_id)
    assert business is not None and customer is not None

    _sync_gst_record(db, invoice=invoice, customer=customer)
    if old_status == InvoiceStatus.DRAFT and payload.status in {
        InvoiceStatus.SENT,
        InvoiceStatus.PARTIALLY_PAID,
        InvoiceStatus.PAID,
        InvoiceStatus.OVERDUE,
    }:
        post_invoice_finalization(db, invoice=invoice, actor_user_id=membership.user_id)
    elif payload.status == InvoiceStatus.CANCELLED and old_status != InvoiceStatus.DRAFT:
        reverse_invoice_entries(
            db,
            invoice=invoice,
            reason=f"Invoice {invoice.invoice_number} cancelled",
            actor_user_id=membership.user_id,
        )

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
            "to": payload.status.value,
        },
    )
    db.commit()

    loaded = db.scalar(
        select(Invoice)
        .options(selectinload(Invoice.items))
        .where(Invoice.id == invoice.id)
    )
    assert loaded is not None
    return _build_detail_response(db, invoice=loaded, business=business, customer=customer)


@router.delete(
    "/{invoice_id}",
    response_model=MessageResponse,
    summary="Delete a draft invoice (finalized invoices cannot be deleted)",
)
def delete_invoice(
    business_id: str,
    invoice_id: str,
    request: Request,
    membership: BusinessMember = Depends(
        require_business_roles(
            BusinessRole.OWNER,
            BusinessRole.ADMIN,
            BusinessRole.ACCOUNTANT,
        )
    ),
    db: Session = Depends(get_db),
) -> MessageResponse:
    invoice = db.scalar(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.business_id == business_id)
    )
    if invoice is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found.")

    if invoice.status not in EDITABLE_INVOICE_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot delete invoice with status '{invoice.status.value}'. Only draft invoices can be deleted.",
        )

    inv_number = invoice.invoice_number
    inv_id = invoice.id
    db.delete(invoice)
    record_audit_log(
        db,
        action="invoice.deleted",
        entity_type="invoice",
        entity_id=inv_id,
        actor_user_id=membership.user_id,
        business_id=business_id,
        ip_address=get_client_ip(request),
        details={"invoice_number": inv_number},
    )
    db.commit()
    return MessageResponse(message=f"Draft invoice {inv_number} deleted.")


@router.get(
    "/{invoice_id}/pdf",
    summary="Download or preview professional GST tax invoice PDF",
    responses={200: {"content": {"application/pdf": {}}}},
)
def download_invoice_pdf(
    business_id: str,
    invoice_id: str,
    inline: bool = Query(default=False),
    _membership: BusinessMember = Depends(get_business_membership),
    db: Session = Depends(get_db),
) -> Response:
    invoice = db.scalar(
        select(Invoice)
        .options(selectinload(Invoice.items))
        .where(Invoice.id == invoice_id, Invoice.business_id == business_id)
    )
    if invoice is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found.")

    business = db.get(Business, business_id)
    customer = db.get(Customer, invoice.customer_id)
    assert business is not None and customer is not None

    saved_payments = db.scalars(
        select(Payment)
        .where(
            Payment.business_id == business_id,
            Payment.invoice_id == invoice.id,
            Payment.is_voided.is_(False),
        )
        .order_by(Payment.payment_date.asc(), Payment.created_at.asc())
    ).all()

    pdf_bytes = generate_invoice_pdf(
        invoice=invoice,
        items=list(invoice.items),
        business=business,
        customer=customer,
        payments=list(saved_payments),
    )
    safe_number = re.sub(r"[^A-Za-z0-9._-]", "_", invoice.invoice_number)
    disposition = "inline" if inline else "attachment"

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'{disposition}; filename="{safe_number}.pdf"',
            "Cache-Control": "no-store",
        },
    )


@router.get(
    "/{invoice_id}/whatsapp-reminder",
    response_model=WhatsAppReminderResponse,
    summary="Generate click-to-WhatsApp payment reminder link and message (no auto-send)",
)
def get_invoice_whatsapp_reminder(
    business_id: str,
    invoice_id: str,
    _membership: BusinessMember = Depends(get_business_membership),
    db: Session = Depends(get_db),
) -> WhatsAppReminderResponse:
    invoice = db.scalar(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.business_id == business_id)
    )
    if invoice is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found.")

    business = db.get(Business, business_id)
    customer = db.get(Customer, invoice.customer_id)
    assert business is not None and customer is not None

    balance_due = (
        Decimal("0.00")
        if invoice.status in {InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED}
        else max(Decimal("0.00"), invoice.total_amount - invoice.amount_paid)
    )
    reminder = build_whatsapp_reminder(
        business=business,
        customer=customer,
        invoice=invoice,
        balance_due=balance_due,
    )
    return WhatsAppReminderResponse(
        invoice_id=reminder.invoice_id,
        invoice_number=reminder.invoice_number,
        customer_name=reminder.customer_name,
        phone_number=reminder.phone_number,
        balance_due=reminder.balance_due,
        is_overdue=reminder.is_overdue,
        message=reminder.message,
        whatsapp_url=reminder.whatsapp_url,
        delivery_status=reminder.delivery_status,
        disclaimer=reminder.disclaimer,
    )
