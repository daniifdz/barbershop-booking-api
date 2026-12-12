import pytest
from fastapi.testclient import TestClient

from app.config import DEFAULT_CORS_ORIGINS, get_cors_origins
from app.main import app

client = TestClient(app)

ALLOWED = "http://localhost:5173"


def test_preflight_from_allowed_origin_returns_cors_headers():
    response = client.options(
        "/health",
        headers={
            "Origin": ALLOWED,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Authorization, Content-Type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ALLOWED
    methods = {m.strip() for m in response.headers["access-control-allow-methods"].split(",")}
    assert methods == {"GET", "POST", "OPTIONS"}
    allowed = {h.strip().lower() for h in response.headers["access-control-allow-headers"].split(",")}
    assert {"authorization", "content-type"} <= allowed
    assert "x-custom" not in allowed
    assert "access-control-allow-credentials" not in response.headers


def test_preflight_from_disallowed_origin_has_no_allow_origin():
    response = client.options(
        "/health",
        headers={
            "Origin": "https://evil.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert "access-control-allow-origin" not in response.headers


def test_health_exposes_request_id_header():
    response = client.get("/health", headers={"Origin": ALLOWED})

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ALLOWED
    assert response.headers["access-control-expose-headers"] == "X-Request-ID, Retry-After"
    assert "x-request-id" in response.headers


def test_cors_origins_default(monkeypatch):
    monkeypatch.delenv("CORS_ORIGINS", raising=False)

    assert get_cors_origins() == DEFAULT_CORS_ORIGINS


def test_cors_origins_read_from_env(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "https://a.example.com, https://b.example.com ,")

    assert get_cors_origins() == ["https://a.example.com", "https://b.example.com"]


def test_cors_origins_rejects_wildcard(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "https://a.example.com,*")

    with pytest.raises(ValueError):
        get_cors_origins()


def test_cors_origins_strip_trailing_slash(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "https://a.example.com/, https://b.example.com")

    assert get_cors_origins() == ["https://a.example.com", "https://b.example.com"]


def test_unhandled_error_from_allowed_origin_keeps_cors_headers():
    def boom():
        raise RuntimeError("boom")

    app.add_api_route("/_test/boom", boom)
    try:
        failing_client = TestClient(app, raise_server_exceptions=False)
        response = failing_client.get("/_test/boom", headers={"Origin": ALLOWED})
    finally:
        app.router.routes.pop()

    assert response.status_code == 500
    assert response.headers["access-control-allow-origin"] == ALLOWED
    assert response.headers["access-control-expose-headers"] == "X-Request-ID, Retry-After"
    assert "x-request-id" in response.headers

