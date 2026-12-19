"""POST /auth/me/delete: a client erases their own account (GDPR right to erasure)."""

import logging

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.dependencies import get_current_user
from app.main import app
from app.models import User
from app.security import verify_password
from tests.helpers import (
    PASSWORD,
    auth_headers,
    create_user,
    make_appointment,
    make_body,
    set_schedule,
    make_day,
    setup_client_context,
)

EMAIL = "cliente@example.com"  # The client that setup_client_context creates.
INCORRECT_PASSWORD = {"detail": "incorrect password"}
NOT_ALLOWED = {"detail": "barbers and admins cannot delete their account"}
INVALID_TOKEN = {"detail": "invalid or missing token"}
TOO_MANY = {"detail": "too many requests"}

# The clock fixture's "now" is 2030-01-01T00:00:00+00:00.
PAST = "2029-12-20T10:00:00+00:00"
NOW = "2030-01-01T00:00:00+00:00"
FUTURE = "2030-01-07T10:00:00+00:00"
LATER = "2030-01-08T10:00:00+00:00"

# users columns, each anonymized or kept on purpose.
ANONYMIZED = {"email", "full_name", "phone", "password_hash", "active"}
KEPT = {
    "id": "the key that keeps appointments and foreign keys; not personal on its own",
    "role": "always 'client' here; needed to read the history",
    "created_at": "does not identify anyone on its own",
}


def delete_account(client, headers, password=PASSWORD, **kwargs):
    return client.post(
        "/auth/me/delete", json={"password": password}, headers=headers, **kwargs
    )


def user_row(db_session, user_id: int) -> dict:
    # Plain SQL, so the session's cached objects cannot hide what is stored.
    return dict(
        db_session.execute(
            text("SELECT * FROM users WHERE id = :id"), {"id": user_id}
        ).mappings().one()
    )


def statuses(db_session) -> dict[int, str]:
    rows = db_session.execute(text("SELECT id, status FROM appointments"))
    return dict(rows.all())


@pytest.fixture
def safe_client(client):
    """The `client` setup, but answering 500 instead of raising the error."""
    return TestClient(app, raise_server_exceptions=False)


# Columns guard


def test_every_users_column_is_anonymized_or_kept_on_purpose():
    columns = set(User.__table__.columns.keys())

    unknown = columns - ANONYMIZED - set(KEPT)
    stale = (ANONYMIZED | set(KEPT)) - columns
    assert not unknown, (
        f"users has new columns {sorted(unknown)}: anonymize them in "
        "app.account.anonymize_user and add them to ANONYMIZED, or add them "
        "to KEPT with the reason they are not personal data"
    )
    assert not stale, f"These columns no longer exist: {sorted(stale)}"


# Success


def test_client_deletes_their_account(client, db_session):
    client_id, _, _, headers = setup_client_context(client, db_session)
    before = user_row(db_session, client_id)

    response = delete_account(client, headers)

    assert response.status_code == 204
    assert response.content == b""
    after = user_row(db_session, client_id)
    assert after["email"] == f"deleted-{client_id}@deleted.invalid"
    assert after["full_name"] == "Deleted user"
    assert after["phone"] == ""
    assert after["active"] is False
    assert after["password_hash"].startswith("$argon2")
    assert not verify_password(PASSWORD, after["password_hash"])
    for column in KEPT:
        assert after[column] == before[column]
    for column in ANONYMIZED:
        assert after[column] != before[column]


def test_deleted_account_cannot_be_used_and_email_is_free(client, db_session):
    _, _, _, headers = setup_client_context(client, db_session)
    delete_account(client, headers)

    assert client.get("/auth/me", headers=headers).json() == INVALID_TOKEN
    assert delete_account(client, headers).status_code == 401
    login = client.post("/auth/login", json={"email": EMAIL, "password": PASSWORD})
    assert login.status_code == 401

    again = create_user(client, db_session, EMAIL)
    assert user_row(db_session, again)["active"] is True


def test_only_future_confirmed_appointments_are_cancelled(client, db_session):
    client_id, barber_id, service_id, headers = setup_client_context(client, db_session)
    other_id = create_user(client, db_session, "otro@example.com")
    past = make_appointment(db_session, client_id, barber_id, service_id, PAST)
    at_now = make_appointment(db_session, client_id, barber_id, service_id, NOW)
    future = make_appointment(db_session, client_id, barber_id, service_id, FUTURE)
    cancelled = make_appointment(
        db_session, client_id, barber_id, service_id, LATER, status="cancelled"
    )
    others = make_appointment(
        db_session, other_id, barber_id, service_id, "2030-01-09T10:00:00+00:00"
    )

    assert delete_account(client, headers).status_code == 204

    assert statuses(db_session) == {
        past.id: "confirmed",
        at_now.id: "confirmed",  # Already started: kept, as with a cancellation.
        future.id: "cancelled",
        cancelled.id: "cancelled",
        others.id: "confirmed",
    }


def test_cancelled_slot_can_be_booked_again(client, db_session):
    client_id, barber_id, service_id, headers = setup_client_context(client, db_session)
    set_schedule(client, barber_id, [make_day(0, "09:00", "18:00")])
    make_appointment(db_session, client_id, barber_id, service_id, FUTURE)
    delete_account(client, headers)

    create_user(client, db_session, "otro@example.com")
    other = auth_headers(client, "otro@example.com")
    response = client.post(
        "/appointments", json=make_body(barber_id, service_id), headers=other
    )

    assert response.status_code == 201


# Refusals


def test_wrong_password_is_403_and_changes_nothing(client, db_session):
    client_id, barber_id, service_id, headers = setup_client_context(client, db_session)
    appointment = make_appointment(db_session, client_id, barber_id, service_id, FUTURE)
    before = user_row(db_session, client_id)

    response = delete_account(client, headers, password="otra-clave-123")

    assert response.status_code == 403
    assert response.json() == INCORRECT_PASSWORD
    assert user_row(db_session, client_id) == before
    assert statuses(db_session) == {appointment.id: "confirmed"}
    # Not a 401, so the session is still valid.
    assert client.get("/auth/me", headers=headers).status_code == 200


def test_nul_in_the_password_is_a_wrong_password(client, db_session):
    # As in the login: no NUL check, so an old password with NUL is not a 422.
    _, _, _, headers = setup_client_context(client, db_session)

    response = delete_account(client, headers, password=PASSWORD + "\u0000")

    assert response.status_code == 403
    assert response.json() == INCORRECT_PASSWORD


@pytest.mark.parametrize("email", ["admin@example.com", "pedro@example.com"])
def test_barbers_and_admins_get_409_before_the_password_is_checked(
    client, db_session, monkeypatch, email
):
    setup_client_context(client, db_session)
    headers = auth_headers(client, email)
    user_id = db_session.scalar(text("SELECT id FROM users WHERE email = :e"), {"e": email})
    before = user_row(db_session, user_id)

    def fail(*args):
        raise AssertionError("the password must not be checked")

    monkeypatch.setattr("app.routers.auth.verify_password", fail)

    response = delete_account(client, headers)

    assert response.status_code == 409
    assert response.json() == NOT_ALLOWED
    assert user_row(db_session, user_id) == before


def test_without_token_is_401(client):
    response = client.post("/auth/me/delete", json={"password": PASSWORD})

    assert response.status_code == 401


@pytest.mark.parametrize(
    "body", [{}, {"password": "x" * 129}], ids=["missing", "too-long"]
)
def test_invalid_body_is_422(client, db_session, body):
    _, _, _, headers = setup_client_context(client, db_session)

    response = client.post("/auth/me/delete", json=body, headers=headers)

    assert response.status_code == 422


# Rate limiting


def test_five_wrong_passwords_block_that_user(client, db_session):
    _, _, _, headers = setup_client_context(client, db_session)
    for _ in range(5):
        assert delete_account(client, headers, password="otra-clave-123").status_code == 403

    response = delete_account(client, headers)

    assert response.status_code == 429
    assert response.json() == TOO_MANY
    assert 0 < int(response.headers["Retry-After"]) <= 900


def test_ip_limit_counts_every_attempt(client, db_session, monkeypatch):
    setup_client_context(client, db_session)
    tokens = []
    for number in range(3):
        email = f"c{number}@example.com"
        create_user(client, db_session, email)
        tokens.append(auth_headers(client, email))
    # 4 + 4 + 2 attempts: no user reaches 5 failures, the IP reaches 10.
    for headers, attempts in zip(tokens, (4, 4, 2)):
        for _ in range(attempts):
            assert delete_account(client, headers, password="mala-123").status_code == 403

    monkeypatch.setattr(
        "app.routers.auth.verify_password",
        lambda *args: pytest.fail("the password must not be checked"),
    )
    response = delete_account(client, tokens[2])

    assert response.status_code == 429
    assert 0 < int(response.headers["Retry-After"]) <= 60


# One transaction


def test_failure_after_cancelling_changes_nothing(safe_client, db_session, monkeypatch):
    client_id, barber_id, service_id, headers = setup_client_context(safe_client, db_session)
    appointment = make_appointment(db_session, client_id, barber_id, service_id, FUTURE)
    before = user_row(db_session, client_id)

    def broken(user):
        raise RuntimeError("anonymization failed")

    # Runs after the appointments are cancelled, before the commit.
    monkeypatch.setattr("app.account.anonymize_user", broken)

    response = delete_account(safe_client, headers)

    assert response.status_code == 500
    assert statuses(db_session) == {appointment.id: "confirmed"}
    assert user_row(db_session, client_id) == before


# Races: the user is read again, locked, inside the transaction


@pytest.fixture
def stale_current_user(client, db_session, engine):
    """A user deactivated in the database whom get_current_user still lets in.

    Stands in for a request that passed authentication just before another one
    deleted the account. There is no real concurrency test, as with overlaps.
    """
    client_id, barber_id, service_id, headers = setup_client_context(client, db_session)
    # Before the override, which also replaces the admin behind require_roles.
    set_schedule(client, barber_id, [make_day(0, "09:00", "18:00")])
    user = db_session.get(User, client_id)  # Loaded while still active.
    # Deactivated from another connection, as the other request would do; the
    # session keeps its unchanged copy, like a request that already passed auth.
    with engine.begin() as conn:
        conn.execute(text("UPDATE users SET active = false WHERE id = :id"), {"id": client_id})
    assert user.active is True
    app.dependency_overrides[get_current_user] = lambda: user
    return client_id, barber_id, service_id, headers


def test_booking_for_a_user_deleted_meanwhile_is_401(client, db_session, stale_current_user):
    _, barber_id, service_id, headers = stale_current_user

    response = client.post(
        "/appointments", json=make_body(barber_id, service_id), headers=headers
    )

    assert response.status_code == 401
    assert response.json() == INVALID_TOKEN
    assert db_session.scalar(text("SELECT count(*) FROM appointments")) == 0


def test_deleting_an_account_deleted_meanwhile_is_401(client, db_session, stale_current_user):
    client_id, _, _, headers = stale_current_user

    response = delete_account(client, headers)

    assert response.status_code == 401
    assert response.json() == INVALID_TOKEN
    assert user_row(db_session, client_id)["email"] == EMAIL


# Log hygiene


def test_personal_data_is_not_in_the_response_or_logs(client, db_session, caplog):
    name = "SENTINEL-NAME-5b1e"
    email = "sentinel-mail-5b1e@example.com"
    phone = "+447700900517"
    client.post(
        "/auth/register",
        json={"email": email, "password": PASSWORD, "full_name": name, "phone": phone},
    )
    headers = auth_headers(client, email)
    caplog.clear()
    # INFO everywhere, as in production; DEBUG for the app's own loggers.
    caplog.set_level(logging.INFO)
    caplog.set_level(logging.DEBUG, logger="app")

    response = delete_account(client, headers)

    assert response.status_code == 204
    assert caplog.records  # Guards against passing because nothing was logged.
    for value in (name, email, phone):
        assert value not in response.text
        assert value not in caplog.text
