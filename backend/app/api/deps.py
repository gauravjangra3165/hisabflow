from collections.abc import Callable

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import ensure_utc, hash_token, utc_now
from app.db.session import get_db
from app.models import Business, BusinessMember, User, UserSession
from app.models.enums import BusinessRole


def extract_raw_token(request: Request) -> str | None:
    """Extract session token from Authorization Bearer header or HttpOnly cookie."""
    auth_header = request.headers.get("Authorization")
    if auth_header:
        parts = auth_header.split(" ", 1)
        if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1].strip():
            return parts[1].strip()

    cookie_name = get_settings().SESSION_COOKIE_NAME
    cookie_token = request.cookies.get(cookie_name)
    if cookie_token and cookie_token.strip():
        return cookie_token.strip()

    return None


def get_client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def get_current_session(
    request: Request,
    db: Session = Depends(get_db),
) -> UserSession:
    """Resolve and validate the active database-backed user session."""
    raw_token = extract_raw_token(request)
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token_digest = hash_token(raw_token)
    session = db.scalar(
        select(UserSession).where(UserSession.token_hash == token_digest)
    )
    if session is None or session.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    now = utc_now()
    if ensure_utc(session.expires_at) <= now:
        session.revoked_at = now
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has expired. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    session.last_used_at = now
    db.flush()
    return session


def get_current_user(
    session: UserSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> User:
    """Return the authenticated active user associated with the current session."""
    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is unavailable.",
        )
    return user


def get_business_membership(
    business_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BusinessMember:
    """Enforce strict business-level isolation: user must be an active member of business_id."""
    business = db.get(Business, business_id)
    if business is None or not business.is_active:
        # Return 403/404 without leaking cross-tenant existence when not a member.
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this business.",
        )

    membership = db.scalar(
        select(BusinessMember).where(
            BusinessMember.business_id == business_id,
            BusinessMember.user_id == user.id,
            BusinessMember.is_active.is_(True),
        )
    )
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this business.",
        )

    return membership


def require_business_roles(
    *allowed_roles: BusinessRole,
) -> Callable[..., BusinessMember]:
    """Dependency factory enforcing RBAC within a specific business."""
    allowed = set(allowed_roles)

    def _dependency(
        membership: BusinessMember = Depends(get_business_membership),
    ) -> BusinessMember:
        if membership.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient role permissions for this action.",
            )
        return membership

    return _dependency
