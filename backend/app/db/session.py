import logging
from collections.abc import Generator
from typing import Literal

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.exceptions import DatabaseNotConfiguredError

logger = logging.getLogger(__name__)

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None

DatabaseStatus = Literal["connected", "not_configured", "unavailable"]


def get_engine(settings: Settings | None = None) -> Engine | None:
    """Create and cache the SQLAlchemy engine if DATABASE_URL is configured."""
    global _engine, _session_factory

    active_settings = settings or get_settings()
    if not active_settings.DATABASE_URL:
        return None

    if _engine is None:
        db_url = active_settings.DATABASE_URL
        connect_args: dict[str, object] = {}
        is_sqlite = db_url.startswith("sqlite")

        if db_url.startswith("postgresql"):
            connect_args["connect_timeout"] = 3
        elif is_sqlite:
            connect_args["check_same_thread"] = False

        engine_kwargs: dict[str, object] = {
            "pool_pre_ping": active_settings.DB_POOL_PRE_PING,
            "connect_args": connect_args,
        }
        if not is_sqlite:
            engine_kwargs["pool_size"] = active_settings.DB_POOL_SIZE
            engine_kwargs["max_overflow"] = active_settings.DB_MAX_OVERFLOW

        _engine = create_engine(db_url, **engine_kwargs)

        if is_sqlite:
            @event.listens_for(_engine, "connect")
            def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record):
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()

        _session_factory = sessionmaker(
            bind=_engine,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )
        logger.info(
            "SQLAlchemy engine initialized (dialect=%s, pool_pre_ping=%s)",
            _engine.dialect.name,
            active_settings.DB_POOL_PRE_PING,
        )

    return _engine


def get_session_factory() -> sessionmaker[Session] | None:
    """Return the configured sessionmaker, initializing the engine lazily if needed."""
    if _session_factory is None:
        get_engine()
    return _session_factory


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a transactional SQLAlchemy database session."""
    factory = get_session_factory()
    if factory is None:
        raise DatabaseNotConfiguredError("DATABASE_URL is not configured.")

    session = factory()
    try:
        yield session
    finally:
        session.close()


def check_database_health(settings: Settings | None = None) -> tuple[DatabaseStatus, str]:
    """Safely check configured database connectivity without exposing credentials."""
    active_settings = settings or get_settings()
    if not active_settings.DATABASE_URL:
        return (
            "not_configured",
            "DATABASE_URL is not set. Configure PostgreSQL in backend/.env to enable persistence.",
        )

    try:
        engine = get_engine(active_settings)
        if engine is None:
            return (
                "not_configured",
                "DATABASE_URL is not set. Configure PostgreSQL in backend/.env to enable persistence.",
            )
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return ("connected", f"Database connection is healthy ({engine.dialect.name}).")
    except (SQLAlchemyError, OSError, ValueError, ImportError) as exc:
        logger.warning("Database connectivity check failed: %s", type(exc).__name__)
        if isinstance(exc, ImportError):
            return (
                "unavailable",
                "Database driver could not be loaded on this system. Check driver installation or system policy.",
            )
        return (
            "unavailable",
            "Unable to connect to the configured database.",
        )


def dispose_engine() -> None:
    """Dispose the cached SQLAlchemy engine during shutdown or test teardown."""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
        logger.info("SQLAlchemy engine disposed")
    _engine = None
    _session_factory = None
