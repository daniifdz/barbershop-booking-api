import logging

from tests.helpers import PASSWORD, auth_headers, create_user, setup_client_context
import pytest
from sqlalchemy import text

from app.dependencies import get_current_user
from app.main import app
from app.models import User

EMAIL = "cliente@example.com" 
NEW_PASSWORD = "a-different-passphrase-42"
INCORRECT_PASSWORD = {"detail": "incorrect password"}
INVALID_TOKEN = {"detail": "invalid or missing token"}
TOO_MANY = {"detail": "too many requests"}


def change_password(client, headers, current=PASSWORD, new=NEW_PASSWORD, **kwargs):
    return client.post(
        "/auth/me/password",
        json={"current_password": current, "new_password": new},
        headers=headers,
        **kwargs,
    )
    
def login(client, password):
    return client.post("/auth/login", json={"email": EMAIL, "password": password})    


def test_client_changes_their_password(client, db_session):
    _, _, _, headers = setup_client_context(client, db_session)
    
    response = change_password(client, headers)

    assert response.status_code == 204
    assert response.content == b""
    assert login(client, NEW_PASSWORD).status_code == 200
    assert login(client, PASSWORD).status_code == 401
    
    

def test_wrong_current_password_is_403_and_changes_nothing(client, db_session):
    _, _, _, headers = setup_client_context(client, db_session)

    response = change_password(client, headers, current="not-the-password")

    assert response.status_code == 403
    assert response.json() == INCORRECT_PASSWORD
    assert login(client, PASSWORD).status_code == 200
    assert login(client, NEW_PASSWORD).status_code == 401
    assert client.get("/auth/me", headers=headers).status_code == 200
    
    
@pytest.mark.parametrize(
    "new",
    ["Zq9-xx", "Zq9-" + "x" * 130, "Zq9-valid-password\x00with-nul"],
    ids=["too-short", "too-long", "nul"],
)
def test_invalid_new_password_is_422_and_changes_nothing(client, db_session, new):
    _, _, _, headers = setup_client_context(client, db_session)

    response = change_password(client, headers, new=new)

    assert response.status_code == 422
    assert "Zq9-" not in response.text  
    assert login(client, PASSWORD).status_code == 200
    
    
def test_new_password_equal_to_the_current_one_is_422(client, db_session):
    _, _, _, headers = setup_client_context(client, db_session)

    response = change_password(client, headers, new=PASSWORD)

    assert response.status_code == 422
    assert PASSWORD not in response.text
    
    
def test_five_wrong_current_passwords_block_that_user(client, db_session):
    _, _, _, headers = setup_client_context(client, db_session)
    for _ in range(5):
        assert change_password(client, headers, current="otra-clave-123").status_code == 403

    response = change_password(client, headers)

    assert response.status_code == 429
    assert response.json() == TOO_MANY
    assert 0 < int(response.headers["Retry-After"]) <= 900


def test_a_successful_change_is_taken_back_from_the_count(client, db_session):
    _, _, _, headers = setup_client_context(client, db_session)
    for _ in range(4):
        assert change_password(client, headers, current="otra-clave-123").status_code == 403
    assert change_password(client, headers).status_code == 204

    response = change_password(client, headers, current="otra-clave-123")

    assert response.status_code == 403


def test_without_token_is_401(client):
    response = change_password(client, headers=None)

    assert response.status_code == 401
    assert response.json() == INVALID_TOKEN


def test_response_is_not_cacheable(client, db_session):
    _, _, _, headers = setup_client_context(client, db_session)

    response = change_password(client, headers)

    assert response.status_code == 204
    assert response.headers.get_list("cache-control") == ["no-store"]


@pytest.mark.parametrize("email", ["admin@example.com", "pedro@example.com"])
def test_barbers_and_admins_can_change_their_password(client, db_session, email):
    # Unlike deleting the account, which answers them 409.
    setup_client_context(client, db_session)
    headers = auth_headers(client, email)

    response = change_password(client, headers)

    assert response.status_code == 204
    new_login = client.post("/auth/login", json={"email": email, "password": NEW_PASSWORD})
    assert new_login.status_code == 200
    old_login = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert old_login.status_code == 401


def test_inactive_user_gets_the_invalid_token_401_and_keeps_the_password(client, db_session):
    client_id, _, _, headers = setup_client_context(client, db_session)
    # Plain SQL, so the session's cached objects cannot hide what is stored.
    read_hash = text("SELECT password_hash FROM users WHERE id = :id")
    before = db_session.scalar(read_hash, {"id": client_id})
    db_session.execute(
        text("UPDATE users SET active = false WHERE id = :id"), {"id": client_id}
    )
    db_session.commit()

    inactive = change_password(client, headers)
    invalid = change_password(client, {"Authorization": "Bearer not-a-real-token"})

    assert db_session.scalar(read_hash, {"id": client_id}) == before
    assert inactive.status_code == invalid.status_code == 401
    assert inactive.json() == invalid.json() == INVALID_TOKEN
    assert inactive.headers["WWW-Authenticate"] == invalid.headers["WWW-Authenticate"]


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
            assert change_password(client, headers, current="mala-123").status_code == 403

    monkeypatch.setattr(
        "app.routers.auth.verify_password",
        lambda *args: pytest.fail("the password must not be checked"),
    )
    response = change_password(client, tokens[2])

    assert response.status_code == 429
    assert response.json() == TOO_MANY
    assert 0 < int(response.headers["Retry-After"]) <= 60


def test_changing_the_password_of_an_account_deleted_meanwhile_is_401(
    client, db_session, engine
):
    client_id, _, _, headers = setup_client_context(client, db_session)
    read_hash = text("SELECT password_hash FROM users WHERE id = :id")
    before = db_session.scalar(read_hash, {"id": client_id})
    # As stale_current_user in test_account_deletion.py: deactivated from another
    # connection after this request passed authentication.
    user = db_session.get(User, client_id)
    with engine.begin() as conn:
        conn.execute(text("UPDATE users SET active = false WHERE id = :id"), {"id": client_id})
    assert user.active is True
    app.dependency_overrides[get_current_user] = lambda: user

    response = change_password(client, headers)

    assert response.status_code == 401
    assert response.json() == INVALID_TOKEN
    assert db_session.scalar(read_hash, {"id": client_id}) == before


def test_nul_in_the_current_password_is_a_wrong_password(client, db_session):
    # As in the login: no NUL check, so an old password with NUL is not a 422.
    _, _, _, headers = setup_client_context(client, db_session)

    response = change_password(client, headers, current=PASSWORD + "\u0000")

    assert response.status_code == 403
    assert response.json() == INCORRECT_PASSWORD


@pytest.mark.parametrize(
    ("current", "new", "status"),
    [
        (PASSWORD, "SENTINEL-new-5b1e", 204),
        ("SENTINEL-wrong-5b1e", "SENTINEL-new-5b1e", 403),
        (PASSWORD, "SENTINEL-new-5b1e" + "x" * 128, 422),
        (PASSWORD, PASSWORD, 422),
    ],
    ids=["success", "wrong-current", "invalid-new", "same-as-current"],
)
def test_passwords_are_not_in_the_response_or_logs(
    client, db_session, caplog, current, new, status
):
    _, _, _, headers = setup_client_context(client, db_session)
    caplog.clear()
    # INFO everywhere, as in production; DEBUG for the app's own loggers.
    caplog.set_level(logging.INFO)
    caplog.set_level(logging.DEBUG, logger="app")

    response = change_password(client, headers, current=current, new=new)

    assert response.status_code == status
    assert caplog.records  # Guards against passing because nothing was logged.
    for value in (current, new):
        assert value not in response.text
        assert value not in caplog.text
