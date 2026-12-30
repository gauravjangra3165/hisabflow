from sqlalchemy.orm import Session

from app.core.security import utc_now
from app.models import AuditLog


def record_audit_log(
    db: Session,
    *,
    action: str,
    entity_type: str,
    entity_id: str | None = None,
    actor_user_id: str | None = None,
    business_id: str | None = None,
    ip_address: str | None = None,
    details: dict[str, object] | None = None,
) -> AuditLog:
    """Persist an audit log entry. Never include plain-text passwords or raw tokens in details."""
    entry = AuditLog(
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        actor_user_id=actor_user_id,
        business_id=business_id,
        ip_address=ip_address,
        details=details,
        created_at=utc_now(),
    )
    db.add(entry)
    return entry
