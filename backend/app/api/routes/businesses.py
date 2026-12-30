from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import (
    get_business_membership,
    get_client_ip,
    get_current_session,
    get_current_user,
    require_business_roles,
)
from app.core.security import utc_now
from app.db.session import get_db
from app.models import (
    AuditLog,
    Business,
    BusinessMember,
    Subscription,
    User,
    UserSession,
)
from app.models.enums import BusinessRole, SubscriptionStatus
from app.schemas.auth import MessageResponse
from app.schemas.business import (
    AddMemberRequest,
    AuditLogResponse,
    BusinessCreateRequest,
    BusinessMemberResponse,
    BusinessResponse,
    BusinessUpdateRequest,
)
from app.services.audit import record_audit_log

router = APIRouter(prefix="/businesses", tags=["Businesses & RBAC"])


@router.get(
    "",
    response_model=list[BusinessResponse],
    summary="List businesses the authenticated user belongs to",
)
def list_my_businesses(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[BusinessResponse]:
    rows = db.execute(
        select(Business, BusinessMember.role)
        .join(BusinessMember, BusinessMember.business_id == Business.id)
        .where(
            BusinessMember.user_id == user.id,
            BusinessMember.is_active.is_(True),
            Business.is_active.is_(True),
        )
        .order_by(Business.created_at.asc())
    ).all()

    result: list[BusinessResponse] = []
    for business, role in rows:
        item = BusinessResponse.model_validate(business)
        item.role = role
        result.append(item)
    return result


@router.post(
    "",
    response_model=BusinessResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new isolated business workspace",
)
def create_business(
    payload: BusinessCreateRequest,
    request: Request,
    user: User = Depends(get_current_user),
    session: UserSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> BusinessResponse:
    now = utc_now()
    business = Business(
        name=payload.name,
        legal_name=payload.legal_name,
        business_type=payload.business_type,
        gstin=payload.gstin,
        pan=payload.pan,
        state_code=payload.state_code,
        currency_code=payload.currency_code or "INR",
        address=payload.address,
        city=payload.city,
        pincode=payload.pincode,
        email=payload.email,
        phone=payload.phone,
        is_active=True,
    )
    db.add(business)
    db.flush()

    membership = BusinessMember(
        business_id=business.id,
        user_id=user.id,
        role=BusinessRole.OWNER,
        is_active=True,
    )
    subscription = Subscription(
        business_id=business.id,
        plan_code="free",
        status=SubscriptionStatus.TRIALING,
        billing_cycle="monthly",
        starts_at=now,
    )
    db.add_all([membership, subscription])
    session.active_business_id = business.id

    record_audit_log(
        db,
        action="business.created",
        entity_type="business",
        entity_id=business.id,
        actor_user_id=user.id,
        business_id=business.id,
        ip_address=get_client_ip(request),
        details={"name": business.name},
    )
    db.commit()
    db.refresh(business)

    response = BusinessResponse.model_validate(business)
    response.role = BusinessRole.OWNER
    return response


@router.get(
    "/{business_id}",
    response_model=BusinessResponse,
    summary="Get details for an accessible business",
)
def get_business(
    business_id: str,
    membership: BusinessMember = Depends(get_business_membership),
    db: Session = Depends(get_db),
) -> BusinessResponse:
    business = db.get(Business, business_id)
    if business is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Business not found.")

    response = BusinessResponse.model_validate(business)
    response.role = membership.role
    return response


@router.patch(
    "/{business_id}",
    response_model=BusinessResponse,
    summary="Update business details (owner or admin only)",
)
def update_business(
    business_id: str,
    payload: BusinessUpdateRequest,
    request: Request,
    membership: BusinessMember = Depends(
        require_business_roles(BusinessRole.OWNER, BusinessRole.ADMIN)
    ),
    db: Session = Depends(get_db),
) -> BusinessResponse:
    business = db.get(Business, business_id)
    if business is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Business not found.")

    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(business, field, value)

    if updates:
        record_audit_log(
            db,
            action="business.updated",
            entity_type="business",
            entity_id=business.id,
            actor_user_id=membership.user_id,
            business_id=business.id,
            ip_address=get_client_ip(request),
            details={"fields": sorted(updates.keys())},
        )
        db.commit()
        db.refresh(business)

    response = BusinessResponse.model_validate(business)
    response.role = membership.role
    return response


@router.get(
    "/{business_id}/members",
    response_model=list[BusinessMemberResponse],
    summary="List members of a business",
)
def list_business_members(
    business_id: str,
    _membership: BusinessMember = Depends(get_business_membership),
    db: Session = Depends(get_db),
) -> list[BusinessMemberResponse]:
    rows = db.execute(
        select(BusinessMember, User)
        .join(User, User.id == BusinessMember.user_id)
        .where(
            BusinessMember.business_id == business_id,
            BusinessMember.is_active.is_(True),
        )
        .order_by(BusinessMember.created_at.asc())
    ).all()

    return [
        BusinessMemberResponse(
            id=member.id,
            business_id=member.business_id,
            user_id=member.user_id,
            email=user.email,
            full_name=user.full_name,
            role=member.role,
            is_active=member.is_active,
            created_at=member.created_at,
        )
        for member, user in rows
    ]


@router.post(
    "/{business_id}/members",
    response_model=BusinessMemberResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add an existing user to a business with a role (owner or admin only)",
)
def add_business_member(
    business_id: str,
    payload: AddMemberRequest,
    request: Request,
    actor_membership: BusinessMember = Depends(
        require_business_roles(BusinessRole.OWNER, BusinessRole.ADMIN)
    ),
    db: Session = Depends(get_db),
) -> BusinessMemberResponse:
    if payload.role == BusinessRole.OWNER and actor_membership.role != BusinessRole.OWNER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only a business owner can assign the owner role.",
        )

    target_user = db.scalar(select(User).where(User.email == payload.email))
    if target_user is None or not target_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No active user account found with that email address.",
        )

    existing = db.scalar(
        select(BusinessMember).where(
            BusinessMember.business_id == business_id,
            BusinessMember.user_id == target_user.id,
        )
    )
    if existing is not None:
        if existing.is_active:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="User is already a member of this business.",
            )
        existing.is_active = True
        existing.role = payload.role
        member = existing
    else:
        member = BusinessMember(
            business_id=business_id,
            user_id=target_user.id,
            role=payload.role,
            is_active=True,
        )
        db.add(member)

    db.flush()
    record_audit_log(
        db,
        action="business.member_added",
        entity_type="business_member",
        entity_id=member.id,
        actor_user_id=actor_membership.user_id,
        business_id=business_id,
        ip_address=get_client_ip(request),
        details={"member_user_id": target_user.id, "role": payload.role.value},
    )
    db.commit()
    db.refresh(member)

    return BusinessMemberResponse(
        id=member.id,
        business_id=member.business_id,
        user_id=target_user.id,
        email=target_user.email,
        full_name=target_user.full_name,
        role=member.role,
        is_active=member.is_active,
        created_at=member.created_at,
    )


@router.delete(
    "/{business_id}/members/{member_id}",
    response_model=MessageResponse,
    summary="Remove a member from a business (owner or admin only)",
)
def remove_business_member(
    business_id: str,
    member_id: str,
    request: Request,
    actor_membership: BusinessMember = Depends(
        require_business_roles(BusinessRole.OWNER, BusinessRole.ADMIN)
    ),
    db: Session = Depends(get_db),
) -> MessageResponse:
    member = db.scalar(
        select(BusinessMember).where(
            BusinessMember.id == member_id,
            BusinessMember.business_id == business_id,
            BusinessMember.is_active.is_(True),
        )
    )
    if member is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Member not found in this business.",
        )

    if member.role == BusinessRole.OWNER:
        owners = db.scalars(
            select(BusinessMember).where(
                BusinessMember.business_id == business_id,
                BusinessMember.role == BusinessRole.OWNER,
                BusinessMember.is_active.is_(True),
            )
        ).all()
        if len(owners) <= 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot remove the only owner of a business.",
            )
        if actor_membership.role != BusinessRole.OWNER:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only an owner can remove another owner.",
            )

    member.is_active = False
    record_audit_log(
        db,
        action="business.member_removed",
        entity_type="business_member",
        entity_id=member.id,
        actor_user_id=actor_membership.user_id,
        business_id=business_id,
        ip_address=get_client_ip(request),
        details={"member_user_id": member.user_id},
    )
    db.commit()
    return MessageResponse(message="Member removed from business.")


@router.get(
    "/{business_id}/audit-logs",
    response_model=list[AuditLogResponse],
    summary="List recent audit logs for a business (owner or admin only)",
)
def list_business_audit_logs(
    business_id: str,
    _membership: BusinessMember = Depends(
        require_business_roles(BusinessRole.OWNER, BusinessRole.ADMIN)
    ),
    db: Session = Depends(get_db),
) -> list[AuditLogResponse]:
    logs = db.scalars(
        select(AuditLog)
        .where(AuditLog.business_id == business_id)
        .order_by(AuditLog.created_at.desc())
        .limit(100)
    ).all()
    return [AuditLogResponse.model_validate(entry) for entry in logs]
