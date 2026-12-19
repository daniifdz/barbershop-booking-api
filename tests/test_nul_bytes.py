"""PostgreSQL text cannot hold NUL (U+0000), so every text input rejects it with 422."""

import logging

import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.helpers import PASSWORD, auth_headers, create_user

NUL_MESSAGE = "must not contain NUL characters"
SENTINEL = "SENTINEL-4d9b2e"

USER = {
    "email": "nul@example.com",
    "password": PASSWORD,
    "full_name": "Ana",
    "phone": "600123456",
}
SERVICE = {"name": "Corte", "duration_minutes": 30, "price": "10.00"}

# Each text field a client can send: (endpoint, field). Phone has its own tests.
FIELDS = [
    ("/auth/register", "email"),
    ("/auth/register", "password"),
    ("/auth/register", "full_name"),
    # The login password is left out on purpose: it answers 401, see LoginRequest.
    ("/auth/login", "email"),
    ("/barbers", "display_name"),
    ("/services", "name"),
]
FIELD_IDS = [f"{path.strip('/')}-{field}" for path, field in FIELDS]

# Accents and "ñ" must keep working.
VALID_TEXT = {
    "email": "muñoz@example.es",
    "password": "contraseña-ÁÉÍ",
    "full_name": "Ánxela Muñoz Peña",
    "display_name": "Íñigo",
    "name": "Corte y peinado señor",
}


@pytest.fixture
def safe_client(client):
    """The `client` setup, but answering 500 instead of raising the error."""
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def send(safe_client, db_session):
    """Sends one value in one field of the endpoint's body, with what it needs."""

    def send(path: str, field: str, value: str):
        if path == "/auth/register":
            return safe_client.post(path, json={**USER, field: value})
        if path == "/auth/login":
            body = {"email": USER["email"], "password": PASSWORD, field: value}
            return safe_client.post(path, json=body)

        create_user(safe_client, db_session, "admin@example.com", role="admin")
        headers = auth_headers(safe_client, "admin@example.com")
        if path == "/barbers":
            user_id = create_user(safe_client, db_session, "barber@example.com")
            body = {"user_id": user_id, "display_name": "Pedro", field: value}
        else:
            body = {**SERVICE, field: value}
        return safe_client.post(path, json=body, headers=headers)

    return send


@pytest.mark.parametrize("value", ["Ana\u0000", "\u0000"], ids=["text-then-nul", "only-nul"])
@pytest.mark.parametrize(("path", "field"), FIELDS, ids=FIELD_IDS)
def test_nul_is_rejected_with_422(send, path, field, value):
    response = send(path, field, value)

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", field]


@pytest.mark.parametrize(("path", "field"), FIELDS, ids=FIELD_IDS)
def test_nul_value_is_not_echoed_or_logged(send, caplog, path, field):
    caplog.set_level(logging.DEBUG)
    # Long enough to pass the other rules, so the NUL check is the one that fails.
    value = f"{SENTINEL}\u0000{SENTINEL}"
    if field == "email":
        value = f"{SENTINEL}\u0000@example.com"

    response = send(path, field, value)

    assert response.status_code == 422
    error = response.json()["detail"][0]
    assert error["loc"] == ["body", field]
    if field != "email":  # EmailStr rejects it first, with its own message.
        assert error["msg"] == NUL_MESSAGE
    assert SENTINEL not in response.text
    assert SENTINEL not in caplog.text


@pytest.mark.parametrize(("path", "field"), FIELDS, ids=FIELD_IDS)
def test_text_with_accents_is_accepted(send, safe_client, path, field):
    value = VALID_TEXT[field]
    if path == "/auth/login":
        # The account must exist so that a valid login can succeed.
        safe_client.post("/auth/register", json={**USER, field: value})

    response = send(path, field, value)

    assert response.status_code in (200, 201)
    if field != "password":  # The only field that is never returned.
        assert response.json().get(field, value) == value


def test_nul_in_login_password_is_a_wrong_password(safe_client, db_session):
    # Not a 422: accounts registered before the rule must still get a plain 401.
    create_user(safe_client, db_session, USER["email"])

    response = safe_client.post(
        "/auth/login", json={"email": USER["email"], "password": PASSWORD + "\u0000"}
    )

    assert response.status_code == 401
    assert response.json() == {"detail": "incorrect email or password"}
