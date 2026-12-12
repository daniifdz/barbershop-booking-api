import asyncio
import json

import pytest
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.testclient import TestClient

from app.errors import unhandled_exception_handler, validation_exception_handler
from app.middleware import request_id_middleware
from app.schemas.user import UserCreate
from tests.helpers import auth_headers, create_barber, create_user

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
ALLOWED_CTX_KEYS = {"min_length", "max_length", "gt", "ge", "lt", "le"}


def assert_rejected_without_value(response, value):
    assert response.status_code == 422
    assert value not in response.text
    for error in response.json()["detail"]:
        assert {"type", "loc", "msg"} <= set(error) <= {"type", "loc", "msg", "ctx"}
        assert set(error.get("ctx", {})) <= ALLOWED_CTX_KEYS


def test_short_password_is_not_echoed_on_register(client):
    password = "Zq7#kv"
    min_length = UserCreate.model_json_schema()["properties"]["password"]["minLength"]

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
    assert response.json()["detail"][0]["ctx"] == {"min_length": min_length}


def test_too_long_password_is_not_echoed_on_login(client):
    password = "Zq7#" * 33

    response = client.post(
        "/auth/login", json={"email": "ana@example.com", "password": password}
    )

    assert_rejected_without_value(response, password)
    assert response.json()["detail"][0]["ctx"] == {"max_length": 128}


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


def test_custom_validator_error_has_no_ctx(client, db_session):
    create_user(client, db_session, "admin@example.com", role="admin")
    admin_headers = auth_headers(client, "admin@example.com")
    barber_user_id = create_user(client, db_session, "barber@example.com")
    barber_id = create_barber(client, admin_headers, barber_user_id)
    day = {"weekday": 0, "start_time": "14:00", "end_time": "09:00"}

    response = client.put(
        f"/barbers/{barber_id}/schedule",
        json={"days": [day]},
        headers=admin_headers,
    )

    assert response.status_code == 422
    assert "ctx" not in response.json()["detail"][0]


@pytest.mark.parametrize(
    "ctx, expected",
    [
        ({"gt": 0, "le": 1.5}, {"gt": 0, "le": 1.5}),
        ({"max_length": 7, "actual_length": 8}, {"max_length": 7}),
        ({"ge": 1, "lt": "secret"}, {"ge": 1}),
        ({"ge": 1, "min_length": True}, {"ge": 1}),
        ({"error": ValueError("secret")}, None),
        ({"le": "secret"}, None),
    ],
)
def test_validation_error_ctx_keeps_only_numeric_limits(ctx, expected):
    error = {"type": "value_error", "loc": ("body",), "msg": "invalid", "ctx": ctx}

    response = asyncio.run(
        validation_exception_handler(None, RequestValidationError([error]))
    )

    assert json.loads(response.body)["detail"][0].get("ctx") == expected
    assert b"secret" not in response.body
