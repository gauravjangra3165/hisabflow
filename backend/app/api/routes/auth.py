from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_session, get_current_user
from app.core.config import get_settings
from app.core.security import (
    ensure_utc,
    generate_opaque_token,
    hash_password,
    hash_token,
    utc_now,
    verify_password,
)
from app.db.session import get_db
from app.models import (
    Business,
    BusinessMember,
    PasswordResetToken,
    Subscription,
    User,
    UserSession,
)
from app.models.enums import BusinessRole, SubscriptionStatus
from app.schemas.auth import (
    AuthSessionResponse,
    BusinessMembershipSummary,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    LoginRequest,
    MessageResponse,
    ProfileUpdateRequest,
    RegisterRequest,
    ResetPasswordRequest,
    SwitchBusinessRequest,
    UserPublic,
)
from app.services.audit import record_audit_log
from app.services.email import send_password_reset_email

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _set_session_cookie(response: Response, raw_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.SESSION_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        secure=settings.SESSION_COOKIE_SECURE,
        samesite=settings.SESSION_COOKIE_SAMESITE,
        max_age=settings.SESSION_EXPIRE_HOURS * 3600,
        path="/",
    )


def _clear_session_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=settings.SESSION_COOKIE_NAME,
        httponly=True,
        secure=settings.SESSION_COOKIE_SECURE,
        samesite=settings.SESSION_COOKIE_SAMESITE,
        path="/",
    )


def _load_user_memberships(db: Session, user_id: str) -> list[BusinessMembershipSummary]:
    rows = db.execute(
        select(Business, BusinessMember.role)
        .join(BusinessMember, BusinessMember.business_id == Business.id)
        .where(
            BusinessMember.user_id == user_id,
            BusinessMember.is_active.is_(True),
            Business.is_active.is_(True),
        )
        .order_by(Business.created_at.asc())
    ).all()

    return [
        BusinessMembershipSummary(
            id=business.id,
            name=business.name,
            legal_name=business.legal_name,
            gstin=business.gstin,
            currency_code=business.currency_code,
            role=role,
            is_active=business.is_active,
        )
        for business, role in rows
    ]


def _build_session_response(
    db: Session,
    user: User,
    session: UserSession,
    *,
    access_token: str | None = None,
) -> AuthSessionResponse:
    businesses = _load_user_memberships(db, user.id)
    active_business = next(
        (b for b in businesses if b.id == session.active_business_id),
        businesses[0] if businesses else None,
    )
    return AuthSessionResponse(
        user=UserPublic.model_validate(user),
        active_business=active_business,
        businesses=businesses,
        access_token=access_token,
        expires_at=ensure_utc(session.expires_at),
    )


def _create_user_session(
    db: Session,
    *,
    user: User,
    active_business_id: str | None,
    request: Request,
) -> tuple[UserSession, str]:
    settings = get_settings()
    raw_token = generate_opaque_token(32)
    now = utc_now()
    expires_at = now + timedelta(hours=settings.SESSION_EXPIRE_HOURS)

    session = UserSession(
        user_id=user.id,
        active_business_id=active_business_id,
        token_hash=hash_token(raw_token),
        user_agent=(request.headers.get("user-agent") or "")[:500] or None,
        ip_address=get_client_ip(request),
        created_at=now,
        last_used_at=now,
        expires_at=expires_at,
    )
    db.add(session)
    db.flush()
    return session, raw_token


@router.post(
    "/register",
    response_model=AuthSessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user and initial business workspace",
)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthSessionResponse:
    existing = db.scalar(select(User).where(User.email == payload.email))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    now = utc_now()
    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name,
        phone=payload.phone,
        is_active=True,
        is_email_verified=False,
        last_login_at=now,
    )
    db.add(user)
    db.flush()

    business = Business(
        name=payload.business_name,
        currency_code="INR",
        fiscal_year_start_month=4,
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

    session, raw_token = _create_user_session(
        db,
        user=user,
        active_business_id=business.id,
        request=request,
    )
    record_audit_log(
        db,
        action="auth.register",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=user.id,
        business_id=business.id,
        ip_address=get_client_ip(request),
        details={"email": user.email, "business_name": business.name},
    )
    db.commit()
    db.refresh(user)
    db.refresh(session)

    _set_session_cookie(response, raw_token)
    return _build_session_response(db, user, session, access_token=raw_token)


@router.post(
    "/login",
    response_model=AuthSessionResponse,
    summary="Sign in with email and password",
)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthSessionResponse:
    user = db.scalar(select(User).where(User.email == payload.email))
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        record_audit_log(
            db,
            action="auth.login_failed",
            entity_type="user",
            entity_id=user.id if user else None,
            actor_user_id=user.id if user else None,
            ip_address=get_client_ip(request),
            details={"email": payload.email},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    memberships = _load_user_memberships(db, user.id)
    active_business_id = memberships[0].id if memberships else None
    user.last_login_at = utc_now()

    session, raw_token = _create_user_session(
        db,
        user=user,
        active_business_id=active_business_id,
        request=request,
    )
    record_audit_log(
        db,
        action="auth.login",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=user.id,
        business_id=active_business_id,
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(user)
    db.refresh(session)

    _set_session_cookie(response, raw_token)
    return _build_session_response(db, user, session, access_token=raw_token)


@router.post(
    "/logout",
    response_model=MessageResponse,
    summary="Revoke the current session and sign out",
)
def logout(
    request: Request,
    response: Response,
    session: UserSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> MessageResponse:
    session.revoked_at = utc_now()
    record_audit_log(
        db,
        action="auth.logout",
        entity_type="session",
        entity_id=session.id,
        actor_user_id=session.user_id,
        business_id=session.active_business_id,
        ip_address=get_client_ip(request),
    )
    db.commit()
    _clear_session_cookie(response)
    return MessageResponse(message="Signed out successfully.")


@router.get(
    "/me",
    response_model=AuthSessionResponse,
    summary="Return the authenticated user profile and accessible businesses",
)
def get_me(
    user: User = Depends(get_current_user),
    session: UserSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> AuthSessionResponse:
    db.commit()
    return _build_session_response(db, user, session)


@router.patch(
    "/me",
    response_model=UserPublic,
    summary="Update current user profile details",
)
def update_profile(
    payload: ProfileUpdateRequest,
    request: Request,
    user: User = Depends(get_current_user),
    session: UserSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> UserPublic:
    updated_fields: list[str] = []
    if payload.full_name is not None:
        user.full_name = payload.full_name
        updated_fields.append("full_name")
    if "phone" in payload.model_fields_set:
        user.phone = payload.phone
        updated_fields.append("phone")
    if "designation" in payload.model_fields_set:
        user.designation = payload.designation
        updated_fields.append("designation")

    if updated_fields:
        record_audit_log(
            db,
            action="auth.profile_updated",
            entity_type="user",
            entity_id=user.id,
            actor_user_id=user.id,
            business_id=session.active_business_id,
            ip_address=get_client_ip(request),
            details={"fields": updated_fields},
        )
        db.commit()
        db.refresh(user)

    return UserPublic.model_validate(user)


@router.post(
    "/change-password",
    response_model=MessageResponse,
    summary="Change password for the currently signed-in user",
)
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    user: User = Depends(get_current_user),
    session: UserSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> MessageResponse:
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )

    if verify_password(payload.new_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be different from your current password.",
        )

    now = utc_now()
    user.password_hash = hash_password(payload.new_password)

    # Revoke all other active sessions for this user.
    db.execute(
        update(UserSession)
        .where(
            UserSession.user_id == user.id,
            UserSession.id != session.id,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    record_audit_log(
        db,
        action="auth.password_changed",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=user.id,
        business_id=session.active_business_id,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return MessageResponse(message="Password updated successfully.")


@router.post(
    "/forgot-password",
    response_model=ForgotPasswordResponse,
    summary="Request a single-use password reset token",
)
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> ForgotPasswordResponse:
    settings = get_settings()
    generic_message = (
        "If an account exists for that email address, password reset instructions have been prepared."
    )

    user = db.scalar(select(User).where(User.email == payload.email))
    if user is None or not user.is_active:
        return ForgotPasswordResponse(message=generic_message, email_sent=False)

    now = utc_now()
    # Invalidate prior unused reset tokens for this user.
    db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=now)
    )

    raw_token = generate_opaque_token(32)
    reset_token = PasswordResetToken(
        user_id=user.id,
        token_hash=hash_token(raw_token),
        created_at=now,
        expires_at=now + timedelta(minutes=settings.PASSWORD_RESET_EXPIRE_MINUTES),
    )
    db.add(reset_token)
    record_audit_log(
        db,
        action="auth.password_reset_requested",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=user.id,
        ip_address=get_client_ip(request),
    )
    db.commit()

    email_sent = send_password_reset_email(
        settings,
        to_email=user.email,
        full_name=user.full_name,
        reset_token=raw_token,
    )

    return ForgotPasswordResponse(
        message=generic_message,
        email_sent=email_sent,
        dev_reset_token=raw_token if settings.should_expose_reset_token_in_dev else None,
    )


@router.post(
    "/reset-password",
    response_model=MessageResponse,
    summary="Reset password using a single-use reset token",
)
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> MessageResponse:
    token_digest = hash_token(payload.token)
    reset_record = db.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == token_digest)
    )
    now = utc_now()

    if (
        reset_record is None
        or reset_record.used_at is not None
        or ensure_utc(reset_record.expires_at) <= now
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Reset token is invalid or has expired.",
        )

    user = db.get(User, reset_record.user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Reset token is invalid or has expired.",
        )

    user.password_hash = hash_password(payload.new_password)
    reset_record.used_at = now

    # Revoke all active sessions for the user after a password reset.
    db.execute(
        update(UserSession)
        .where(
            UserSession.user_id == user.id,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    record_audit_log(
        db,
        action="auth.password_reset_completed",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=user.id,
        ip_address=get_client_ip(request),
    )
    db.commit()
    _clear_session_cookie(response)
    return MessageResponse(message="Password has been reset. Please sign in with your new password.")


@router.post(
    "/switch-business",
    response_model=AuthSessionResponse,
    summary="Switch the active business workspace on the current session",
)
def switch_business(
    payload: SwitchBusinessRequest,
    request: Request,
    user: User = Depends(get_current_user),
    session: UserSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> AuthSessionResponse:
    membership = db.scalar(
        select(BusinessMember).where(
            BusinessMember.business_id == payload.business_id,
            BusinessMember.user_id == user.id,
            BusinessMember.is_active.is_(True),
        )
    )
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this business.",
        )

    session.active_business_id = payload.business_id
    record_audit_log(
        db,
        action="auth.business_switched",
        entity_type="business",
        entity_id=payload.business_id,
        actor_user_id=user.id,
        business_id=payload.business_id,
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(session)
    return _build_session_response(db, user, session)
