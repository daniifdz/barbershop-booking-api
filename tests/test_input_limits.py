import asyncio

import pytest
from pydantic import ValidationError

from app.schemas.service import ServiceCreate
from app.seed import SERVICES
from tests.helpers import auth_headers, create_user

MAX_BODY = 16384
ALLOWED_ORIGIN = "http://localhost:5173"
TOO_LARGE = {"detail": "request body too large"}


def email_of_length(length: int) -> str:
    """A valid address of exactly `length` characters (local part 64, labels <= 63)."""
    rest = length - len("a" * 64 + "@" + ".com")
    labels = []
    while rest > 63:
        labels.append("b" * 63)
        rest -= 64
    labels.append("b" * rest)
    return "a" * 64 + "@" + ".".join(labels) + ".com"


VALID_USER = {
    "email": "limits@example.com",
    "password": "hola1234",
    "full_name": "Usuario Prueba",
    "phone": "600000000",
}
SERVICE = {"name": "Corte", "duration_minutes": 30, "price": "10.00"}


def assert_rejected(response, field: str, error_type: str):
    assert response.status_code == 422
    error = response.json()["detail"][0]
    assert error["loc"] == ["body", field]
    assert error["type"] == error_type


def admin_headers(client, db_session) -> dict:
    create_user(client, db_session, "admin@example.com", role="admin")
    return auth_headers(client, "admin@example.com")


@pytest.mark.parametrize(
    "field, value, error_type",
    [
        ("email", email_of_length(255), "value_error"),
        ("password", "x" * 129, "string_too_long"),
        ("full_name", "x" * 101, "string_too_long"),
        ("phone", "+34" + " " * 19 + "612345678", "string_too_long"),
    ],
)
def test_register_rejects_value_over_limit(client, field, value, error_type):
    response = client.post("/auth/register", json={**VALID_USER, field: value})

    assert_rejected(response, field, error_type)


@pytest.mark.parametrize(
    "field, value",
    [
        ("email", email_of_length(254)),
        ("password", "x" * 128),
        ("full_name", "x" * 100),
        ("phone", "+34" + " " * 18 + "612345678"),
    ],
)
def test_register_accepts_value_at_limit(client, field, value):
    response = client.post("/auth/register", json={**VALID_USER, field: value})

    assert response.status_code == 201, response.json()


@pytest.mark.parametrize(
    "field, value, error_type",
    [
        ("email", email_of_length(255), "value_error"),
        ("password", "x" * 129, "string_too_long"),
    ],
)
def test_login_rejects_value_over_limit(client, monkeypatch, field, value, error_type):
    def fail(*args):
        pytest.fail("Argon2 must not run for a rejected login")

    monkeypatch.setattr("app.routers.auth.verify_password", fail)
    body = {"email": "limits@example.com", "password": "hola1234", field: value}

    response = client.post("/auth/login", json=body)

    assert_rejected(response, field, error_type)


def test_login_accepts_values_at_limit(client):
    credentials = {"email": email_of_length(254), "password": "x" * 128}
    client.post("/auth/register", json={**VALID_USER, **credentials})

    response = client.post("/auth/login", json=credentials)

    assert response.status_code == 200


@pytest.mark.parametrize(
    "field, value, error_type",
    [
        ("name", "x" * 101, "string_too_long"),
        ("duration_minutes", 481, "less_than_equal"),
    ],
)
def test_service_rejects_value_over_limit(client, db_session, field, value, error_type):
    headers = admin_headers(client, db_session)

    response = client.post("/services", json={**SERVICE, field: value}, headers=headers)

    assert_rejected(response, field, error_type)


@pytest.mark.parametrize(
    "field, value", [("name", "x" * 100), ("duration_minutes", 480)]
)
def test_service_accepts_value_at_limit(client, db_session, field, value):
    headers = admin_headers(client, db_session)

    response = client.post("/services", json={**SERVICE, field: value}, headers=headers)

    assert response.status_code == 201, response.json()


def test_seed_services_are_within_limits():
    for data in SERVICES:
        try:
            ServiceCreate(**data)
        except ValidationError as error:
            pytest.fail(f"seed service {data['name']!r} breaks the limits: {error}")


@pytest.mark.parametrize("length, status_code", [(100, 201), (101, 422)])
def test_barber_display_name_limit(client, db_session, length, status_code):
    headers = admin_headers(client, db_session)
    user_id = create_user(client, db_session, "pedro@example.com")

    response = client.post(
        "/barbers",
        json={"user_id": user_id, "display_name": "x" * length},
        headers=headers,
    )

    assert response.status_code == status_code, response.json()


def test_schedule_rejects_more_than_seven_days(client, db_session):
    headers = admin_headers(client, db_session)
    day = {"weekday": 0, "start_time": "10:00", "end_time": "14:00"}

    response = client.put(
        "/barbers/1/schedule", json={"days": [day] * 8}, headers=headers
    )

    assert_rejected(response, "days", "too_long")


def json_body_of_size(size: int) -> bytes:
    """A JSON login body padded with whitespace to exactly `size` bytes."""
    body = b'{"email":"limits@example.com","password":"hola1234"}'
    return body + b" " * (size - len(body))


def post_login(client, content, **headers):
    headers = {"Content-Type": "application/json", **headers}
    return client.post("/auth/login", content=content, headers=headers)


def test_body_over_limit_returns_413(client, monkeypatch):
    def fail(*args):
        pytest.fail("the request must not reach the endpoint")

    monkeypatch.setattr("app.routers.auth.verify_password", fail)

    response = post_login(client, json_body_of_size(MAX_BODY + 1))

    assert response.status_code == 413
    assert response.json() == TOO_LARGE


def test_body_at_limit_is_processed(client):
    response = post_login(client, json_body_of_size(MAX_BODY))

    assert response.status_code == 401


def test_chunked_body_over_limit_returns_413(client):
    chunks = iter([b" " * MAX_BODY, b" "])  # No Content-Length header.

    response = post_login(client, chunks)

    assert response.status_code == 413
    assert response.json() == TOO_LARGE


def test_413_keeps_request_id_and_cors_headers(client):
    response = post_login(
        client, json_body_of_size(MAX_BODY + 1), Origin=ALLOWED_ORIGIN
    )

    assert response.status_code == 413
    assert response.headers["x-request-id"]
    assert response.headers["access-control-allow-origin"] == ALLOWED_ORIGIN
    assert response.headers["access-control-expose-headers"] == "X-Request-ID, Retry-After"


def run_body_limit(headers, chunks):
    """Drive the middleware by hand; return (status, chunks read, app was called)."""
    from app.middleware import BodyLimitMiddleware

    messages = [
        {"type": "http.request", "body": chunk, "more_body": i < len(chunks) - 1}
        for i, chunk in enumerate(chunks)
    ]
    sent, read, called = [], [], []

    async def receive():
        read.append(1)
        return messages[len(read) - 1]

    async def send(message):
        sent.append(message)

    async def downstream(scope, receive, send):
        called.append(1)

    scope = {"type": "http", "headers": headers}
    asyncio.run(BodyLimitMiddleware(downstream, max_bytes=10)(scope, receive, send))
    status_code = sent[0]["status"] if sent else None
    return status_code, len(read), bool(called)


def test_declared_oversized_body_is_rejected_without_reading_it():
    result = run_body_limit([(b"content-length", b"11")], [b"x" * 11])

    assert result == (413, 0, False)


def test_streamed_body_is_cut_as_soon_as_it_exceeds_the_limit():
    result = run_body_limit([], [b"x" * 6, b"x" * 6, b"x" * 6])

    assert result == (413, 2, False)


@pytest.mark.parametrize("value", ["0", "-1", "abc"])
def test_invalid_max_body_setting_is_rejected(monkeypatch, value):
    from app.config import get_max_request_body_bytes

    monkeypatch.setenv("MAX_REQUEST_BODY_BYTES", value)

    with pytest.raises(ValueError):
        get_max_request_body_bytes()


def test_max_body_setting_defaults_and_overrides(monkeypatch):
    from app.config import get_max_request_body_bytes

    monkeypatch.delenv("MAX_REQUEST_BODY_BYTES", raising=False)
    assert get_max_request_body_bytes() == MAX_BODY

    monkeypatch.setenv("MAX_REQUEST_BODY_BYTES", "2048")
    assert get_max_request_body_bytes() == 2048
