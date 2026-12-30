from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.db.session import dispose_engine, get_session_factory
from app.main import create_app

BACKEND_DIR = Path(__file__).resolve().parent.parent


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch):
    """Provide a FastAPI TestClient with DATABASE_URL unset (Checkpoint 1 tests)."""
    # Set to empty string (not delenv) so pydantic-settings overrides any local backend/.env value.
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
    get_settings.cache_clear()
    dispose_engine()

    app = create_app()
    with TestClient(app) as test_client:
        yield test_client

    dispose_engine()
    get_settings.cache_clear()


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "hisabflow_test.db"


@pytest.fixture()
def migrated_env(monkeypatch: pytest.MonkeyPatch, db_path: Path):
    """Migrate a fresh temporary SQLite DB with Alembic and configure app settings."""
    db_url = f"sqlite:///{db_path.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("EXPOSE_RESET_TOKEN_IN_DEV", "true")
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
    get_settings.cache_clear()
    dispose_engine()

    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(alembic_cfg, "head")

    yield {"db_url": db_url, "alembic_cfg": alembic_cfg, "db_path": db_path}

    dispose_engine()
    get_settings.cache_clear()


@pytest.fixture()
def db_client(migrated_env):
    """Provide a FastAPI TestClient connected to the Alembic-migrated test database."""
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def db_session(migrated_env):
    """Yield a real SQLAlchemy session against the migrated test database."""
    factory = get_session_factory()
    assert factory is not None
    session = factory()
    try:
        yield session
    finally:
        session.close()
