import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.exceptions import DatabaseNotConfiguredError
from app.db.session import check_database_health, dispose_engine, get_db
from app.main import create_app


def test_root_returns_metadata(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    payload = response.json()
    assert payload["service"] == "HisabFlow API"
    assert payload["health"] == "/health"
    assert payload["docs"] == "/docs"


def test_health_endpoint_without_database(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "HisabFlow API"
    assert payload["database"]["status"] == "not_configured"
    assert payload["database"]["configured"] is False
    assert "DATABASE_URL" in payload["database"]["message"]
    assert payload["timestamp"]


def test_versioned_health_endpoint_matches(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["database"]["status"] == "not_configured"


def test_health_reports_degraded_without_leaking_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret_password = "super-secret-password-value"
    monkeypatch.setenv(
        "DATABASE_URL",
        f"postgresql+psycopg://bad_user:{secret_password}@127.0.0.1:1/nonexistent_db",
    )
    get_settings.cache_clear()
    dispose_engine()

    try:
        app = create_app()
        with TestClient(app) as test_client:
            response = test_client.get("/health")
    finally:
        dispose_engine()
        get_settings.cache_clear()

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "degraded"
    assert payload["database"]["status"] == "unavailable"
    assert payload["database"]["configured"] is True
    assert secret_password not in response.text
    assert "bad_user" not in response.text


def test_check_database_health_connected_via_sqlalchemy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    get_settings.cache_clear()
    dispose_engine()

    try:
        status, message = check_database_health(get_settings())
    finally:
        dispose_engine()
        get_settings.cache_clear()

    assert status == "connected"
    assert "healthy" in message.lower()


def test_get_db_raises_when_not_configured(client: TestClient) -> None:
    generator = get_db()
    with pytest.raises(DatabaseNotConfiguredError):
        next(generator)


def test_cors_allows_configured_origin(client: TestClient) -> None:
    response = client.get("/health", headers={"Origin": "http://localhost:3000"})
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:3000"


def test_cors_blocks_unconfigured_origin(client: TestClient) -> None:
    response = client.get("/health", headers={"Origin": "https://evil.example.com"})
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") is None


def test_unknown_route_returns_standard_error_shape(client: TestClient) -> None:
    response = client.get("/does-not-exist")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "http_404"
