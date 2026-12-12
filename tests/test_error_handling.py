import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.errors import unhandled_exception_handler
from app.middleware import request_id_middleware

SECRET = "secret internal detail"


@pytest.fixture
def boom_client():
    app = FastAPI()
    app.middleware("http")(request_id_middleware)
    app.add_exception_handler(Exception, unhandled_exception_handler)

    @app.get("/boom")
    def boom():
        raise RuntimeError(SECRET)

    return TestClient(app, raise_server_exceptions=False)


def test_unexpected_error_returns_generic_500(boom_client):
    response = boom_client.get("/boom")

    assert response.status_code == 500
    assert response.json()["detail"] == "internal server error"
    assert SECRET not in response.text
    assert response.headers["X-Request-ID"] != "-"
    assert response.headers["X-Request-ID"] == response.json()["request_id"]


def test_unexpected_error_is_logged_with_details(boom_client, caplog):
    boom_client.get("/boom")

    assert SECRET in caplog.text
    assert any(record.levelname == "ERROR" for record in caplog.records)


def test_every_response_has_a_different_request_id(client):
    first = client.get("/health")
    second = client.get("/health")

    assert first.headers["X-Request-ID"] != second.headers["X-Request-ID"]

ALLOWED_ORIGIN = "http://localhost:5173"


def assert_rejected_without_value(response, value):
    assert response.status_code == 422
    assert value not in response.text
    for error in response.json()["detail"]:
        assert set(error) == {"type", "loc", "msg"}


def test_short_password_is_not_echoed_on_register(client):
    password = "Zq7#kv"

    response = client.post(
        "/auth/register",
        json={
            "email": "ana@example.com",
            "password": password,
            "full_name": "Ana",
            "phone": "600000000",
        },
    )

    assert_rejected_without_value(response, password)


def test_too_long_password_is_not_echoed_on_login(client):
    password = "Zq7#" * 33

    response = client.post(
        "/auth/login", json={"email": "ana@example.com", "password": password}
    )

    assert_rejected_without_value(response, password)


def test_invalid_email_is_not_echoed(client):
    email = "ana.privada-example.com"

    response = client.post(
        "/auth/login", json={"email": email, "password": "password123"}
    )

    assert_rejected_without_value(response, email)


def test_validation_error_keeps_type_loc_and_msg(client):
    response = client.post("/auth/login", json={"email": "ana@example.com"})

    assert response.status_code == 422
    assert response.json() == {
        "detail": [
            {"type": "missing", "loc": ["body", "password"], "msg": "Field required"}
        ]
    }


def test_validation_error_keeps_request_id_and_cors_headers(client):
    response = client.post(
        "/auth/login", json={}, headers={"Origin": ALLOWED_ORIGIN}
    )

    assert response.status_code == 422
    assert response.headers["X-Request-ID"]
    assert response.headers["access-control-allow-origin"] == ALLOWED_ORIGIN
    assert (
        response.headers["access-control-expose-headers"]
        == "X-Request-ID, Retry-After"
    )


def test_password_in_truncated_json_is_not_echoed(client):
    password = "Zq7#kv"

    response = client.post(
        "/auth/login",
        content=b'{"email": "ana@example.com", "password": "Zq7#kv"',
        headers={"Content-Type": "application/json"},
    )

    assert_rejected_without_value(response, password)
