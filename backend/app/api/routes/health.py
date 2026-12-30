from datetime import datetime, timezone

from fastapi import APIRouter

from app.core.config import get_settings
from app.db.session import check_database_health
from app.schemas.health import DatabaseHealth, HealthResponse

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse, summary="Check API and database health")
def get_health() -> HealthResponse:
    """Return service metadata and current PostgreSQL connectivity status."""
    settings = get_settings()
    db_status, db_message = check_database_health(settings)
    overall_status = "degraded" if db_status == "unavailable" else "ok"

    return HealthResponse(
        status=overall_status,
        service=settings.APP_NAME,
        environment=settings.APP_ENV,
        version=settings.APP_VERSION,
        timestamp=datetime.now(timezone.utc),
        database=DatabaseHealth(
            status=db_status,
            configured=settings.database_configured,
            message=db_message,
        ),
    )
