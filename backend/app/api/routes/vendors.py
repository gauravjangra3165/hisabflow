from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import (
    get_business_membership,
    get_client_ip,
    require_business_roles,
)
from app.db.session import get_db
from app.models import BusinessMember, Expense, Vendor
from app.models.enums import BusinessRole, ExpenseStatus
from app.schemas.expense import VendorCreateRequest, VendorResponse
from app.services.audit import record_audit_log
from app.services.invoicing import round_money

router = APIRouter(prefix="/businesses/{business_id}/vendors", tags=["Vendors"])

_WRITE_ROLES = (
    BusinessRole.OWNER,
    BusinessRole.ADMIN,
    BusinessRole.ACCOUNTANT,
    BusinessRole.MEMBER,
)


def _compute_vendor_stats(
    db: Session, business_id: str, vendor_ids: list[str]
) -> dict[str, tuple[int, Decimal, Decimal, Decimal]]:
    if not vendor_ids:
        return {}
    rows = db.execute(
        select(
            Expense.vendor_id,
            Expense.status,
            func.count(Expense.id),
            func.coalesce(func.sum(Expense.total_amount), Decimal("0.00")),
        )
        .where(
            Expense.business_id == business_id,
            Expense.vendor_id.in_(vendor_ids),
            Expense.is_archived.is_(False),
            Expense.status.not_in([ExpenseStatus.DRAFT, ExpenseStatus.CANCELLED]),
        )
        .group_by(Expense.vendor_id, Expense.status)
    ).all()

    stats: dict[str, list[object]] = {
        vid: [0, Decimal("0.00"), Decimal("0.00")] for vid in vendor_ids
    }
    for vid, exp_status, count, sum_total in rows:
        if not vid:
            continue
        amt = round_money(Decimal(str(sum_total)))
        stats[vid][0] = int(stats[vid][0]) + int(count)  # type: ignore[arg-type]
        stats[vid][1] = round_money(Decimal(str(stats[vid][1])) + amt)
        if exp_status == ExpenseStatus.PAID:
            stats[vid][2] = round_money(Decimal(str(stats[vid][2])) + amt)

    return {
        vid: (
            int(vals[0]),  # type: ignore[arg-type]
            Decimal(str(vals[1])),
            Decimal(str(vals[2])),
            max(Decimal("0.00"), round_money(Decimal(str(vals[1])) - Decimal(str(vals[2])))),
        )
        for vid, vals in stats.items()
    }


def _to_response(vendor: Vendor, stats: tuple[int, Decimal, Decimal, Decimal] | None = None) -> VendorResponse:
    count, billed, paid, outstanding = stats or (0, Decimal("0.00"), Decimal("0.00"), Decimal("0.00"))
    return VendorResponse(
        id=vendor.id,
        business_id=vendor.business_id,
        name=vendor.name,
        company_name=vendor.company_name,
        email=vendor.email,
        phone=vendor.phone,
        gstin=vendor.gstin,
        state_code=vendor.state_code,
        address=vendor.address,
        notes=vendor.notes,
        is_active=vendor.is_active,
        created_at=vendor.created_at,
        expense_count=count,
        total_billed=billed,
        total_paid=paid,
        outstanding_balance=outstanding,
    )


@router.get("", response_model=list[VendorResponse], summary="List vendors with real balances")
def list_vendors(
    business_id: str,
    search: str | None = Query(default=None, max_length=120),
    _membership: BusinessMember = Depends(get_business_membership),
    db: Session = Depends(get_db),
) -> list[VendorResponse]:
    query = select(Vendor).where(Vendor.business_id == business_id, Vendor.is_active.is_(True))
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        query = query.where(
            or_(
                Vendor.name.ilike(pattern),
                Vendor.company_name.ilike(pattern),
                Vendor.gstin.ilike(pattern),
            )
        )
    vendors = db.scalars(query.order_by(Vendor.name.asc())).all()
    stats_map = _compute_vendor_stats(db, business_id, [v.id for v in vendors])
    return [_to_response(v, stats_map.get(v.id)) for v in vendors]


@router.post(
    "",
    response_model=VendorResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a vendor record",
)
def create_vendor(
    business_id: str,
    payload: VendorCreateRequest,
    request: Request,
    membership: BusinessMember = Depends(require_business_roles(*_WRITE_ROLES)),
    db: Session = Depends(get_db),
) -> VendorResponse:
    state_code = payload.state_code
    if not state_code and payload.gstin and len(payload.gstin) >= 2:
        state_code = payload.gstin[:2]

    vendor = Vendor(
        business_id=business_id,
        name=payload.name,
        company_name=payload.company_name,
        email=payload.email,
        phone=payload.phone,
        gstin=payload.gstin,
        state_code=state_code,
        address=payload.address,
        notes=payload.notes,
        is_active=True,
    )
    db.add(vendor)
    db.flush()

    record_audit_log(
        db,
        action="vendor.created",
        entity_type="vendor",
        entity_id=vendor.id,
        actor_user_id=membership.user_id,
        business_id=business_id,
        ip_address=get_client_ip(request),
        details={"name": vendor.name, "gstin": vendor.gstin},
    )
    db.commit()
    db.refresh(vendor)
    return _to_response(vendor)
