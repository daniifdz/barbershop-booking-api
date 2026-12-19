"""A deactivated user loses access at once, even with a token that has not expired."""

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text

from app.routers import auth
from app.security import create_access_token
from app.seed import seed_admin
from tests.helpers import PASSWORD, auth_headers, create_user

EMAIL = "cliente@example.com"
INVALID_TOKEN = {"detail": "invalid or missing token"}
WRONG_LOGIN = {"detail": "incorrect email or password"}

# The revision before the one that adds users.active.
PREVIOUS_REVISION = "fa933fce3398"


def deactivate(db_session, user_id: int) -> None:
    # Plain SQL: users are deactivated from the database, there is no endpoint.
    db_session.execute(
        text("UPDATE users SET active = false WHERE id = :id"), {"id": user_id}
    )
    db_session.commit()


def bearer(user_id: int) -> dict:
    return {"Authorization": f"Bearer {create_access_token(user_id)}"}


def assert_invalid_token(response) -> None:
    assert response.status_code == 401
    assert response.json() == INVALID_TOKEN
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_active_user_keeps_access(client, db_session):
    create_user(client, db_session, EMAIL)
    headers = auth_headers(client, EMAIL)

    assert client.get("/appointments/me", headers=headers).status_code == 200
    assert client.get("/auth/me", headers=headers).status_code == 200


def test_inactive_user_with_valid_token_gets_401(client, db_session):
    user_id = create_user(client, db_session, EMAIL)
    deactivate(db_session, user_id)

    assert_invalid_token(client.get("/appointments/me", headers=bearer(user_id)))


def test_token_issued_before_deactivation_stops_working(client, db_session):
    user_id = create_user(client, db_session, EMAIL)
    headers = auth_headers(client, EMAIL)
    assert client.get("/appointments/me", headers=headers).status_code == 200

    deactivate(db_session, user_id)

    assert_invalid_token(client.get("/appointments/me", headers=headers))
    assert_invalid_token(client.get("/auth/me", headers=headers))


def test_inactive_and_missing_user_look_the_same(client, db_session):
    user_id = create_user(client, db_session, EMAIL)
    deactivate(db_session, user_id)

    inactive = client.get("/auth/me", headers=bearer(user_id))
    missing = client.get("/auth/me", headers=bearer(user_id + 1000))

    assert inactive.status_code == missing.status_code == 401
    assert inactive.json() == missing.json() == INVALID_TOKEN
    assert inactive.headers["WWW-Authenticate"] == missing.headers["WWW-Authenticate"]


def test_inactive_user_login_looks_like_a_wrong_password(client, db_session):
    user_id = create_user(client, db_session, EMAIL)
    wrong = client.post("/auth/login", json={"email": EMAIL, "password": "otra-clave-123"})
    deactivate(db_session, user_id)

    inactive = client.post("/auth/login", json={"email": EMAIL, "password": PASSWORD})

    assert inactive.status_code == wrong.status_code == 401
    assert inactive.json() == wrong.json() == WRONG_LOGIN
    assert inactive.headers["WWW-Authenticate"] == wrong.headers["WWW-Authenticate"]


def test_inactive_user_login_still_verifies_the_password(client, db_session, monkeypatch):
    # The hash is checked as for any account, so timing does not reveal the state.
    user_id = create_user(client, db_session, EMAIL)
    deactivate(db_session, user_id)
    real_hash = db_session.scalar(
        text("SELECT password_hash FROM users WHERE id = :id"), {"id": user_id}
    )
    calls = []
    verify = auth.verify_password

    def spy(password, hashed):
        calls.append(hashed)
        return verify(password, hashed)

    monkeypatch.setattr(auth, "verify_password", spy)

    response = client.post("/auth/login", json={"email": EMAIL, "password": PASSWORD})

    assert response.status_code == 401
    assert calls == [real_hash]


def test_seed_creates_the_admin_active(db_session):
    seed_admin(db_session, "admin@example.com", "una-clave-de-prueba-123")

    active = db_session.scalar(text("SELECT active FROM users WHERE role = 'admin'"))

    assert active is True


def user_columns(engine) -> set[str]:
    return {column["name"] for column in inspect(engine).get_columns("users")}


@pytest.fixture
def alembic_config(engine, db_session, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", engine.url.render_as_string(hide_password=False))
    config = Config("alembic.ini")
    yield config
    # Leave the schema as the rest of the suite expects it, even if a step failed.
    command.upgrade(config, "head")


def test_active_migration_upgrades_and_downgrades(engine, alembic_config):
    command.downgrade(alembic_config, PREVIOUS_REVISION)
    assert "active" not in user_columns(engine)

    # A user that exists before the column does, as in production.
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (email, password_hash, full_name, phone) "
                "VALUES ('old@example.com', 'x', 'Old User', '+34600000000')"
            )
        )

    command.upgrade(alembic_config, "head")

    column = next(c for c in inspect(engine).get_columns("users") if c["name"] == "active")
    assert column["nullable"] is False
    with engine.connect() as conn:
        assert conn.scalar(text("SELECT active FROM users")) is True


def make_barber_request(client, db_session, user_active: bool):
    create_user(client, db_session, "admin@example.com", role="admin")
    headers = auth_headers(client, "admin@example.com")
    user_id = create_user(client, db_session, EMAIL)
    if not user_active:
        deactivate(db_session, user_id)
    body = {"user_id": user_id, "display_name": "Pedro"}
    return user_id, client.post("/barbers", json=body, headers=headers)


def test_inactive_user_cannot_become_a_barber(client, db_session):
    user_id, response = make_barber_request(client, db_session, user_active=False)

    assert response.status_code == 409
    assert response.json() == {"detail": "user is inactive"}
    # No rollback: the app shares this session, so the query flushes any role
    # change left in memory and a check made after changing the role is caught.
    role = db_session.scalar(text("SELECT role FROM users WHERE id = :id"), {"id": user_id})
    assert role == "client"
    assert db_session.scalar(text("SELECT count(*) FROM barbers")) == 0


def test_active_user_can_become_a_barber(client, db_session):
    user_id, response = make_barber_request(client, db_session, user_active=True)

    assert response.status_code == 201
    db_session.rollback()
    role = db_session.scalar(text("SELECT role FROM users WHERE id = :id"), {"id": user_id})
    assert role == "barber"
