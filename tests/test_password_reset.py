import pytest
from sqlalchemy import text

from app import account
from app.account import NoActiveAccountError, reset_password
from app.schemas.user import UserCreate
from tests.helpers import PASSWORD, auth_headers, create_user

EMAIL = "cliente@example.com"


def login(client, db_session, password, email=EMAIL):
    db_session.rollback()  # Start from what is stored.
    return client.post("/auth/login", json={"email": email, "password": password})


def read_users(engine):
    # Plain SQL on its own connection, so cached objects cannot hide what is stored.
    with engine.connect() as conn:
        return conn.execute(text("SELECT * FROM users ORDER BY id")).all()


def make_account_unusable(client, engine, how: str) -> str:
    """Leave the account as `how` says and return the email to try."""
    if how == "inactive":
        with engine.begin() as conn:
            conn.execute(text("UPDATE users SET active = false"))
    elif how.startswith("deleted"):
        response = client.post(
            "/auth/me/delete", json={"password": PASSWORD}, headers=auth_headers(client, EMAIL)
        )
        assert response.status_code == 204
        if how == "deleted-placeholder-email":
            return read_users(engine)[0].email
    else:
        return "nobody@example.com"
    return EMAIL


UNUSABLE = ["unknown", "inactive", "deleted", "deleted-placeholder-email"]


def test_only_the_temporary_password_works_after_a_reset(client, db_session):
    create_user(client, db_session, EMAIL)

    temporary = reset_password(db_session, EMAIL)

    assert login(client, db_session, temporary).status_code == 200
    assert login(client, db_session, PASSWORD).status_code == 401


def test_temporary_password_is_readable_and_follows_the_registration_rules(client, db_session):
    create_user(client, db_session, EMAIL)

    for _ in range(20):
        temporary = reset_password(db_session, EMAIL)

        UserCreate(email=EMAIL, password=temporary, full_name="Test User", phone="600123456")
        assert len(temporary) == 12
        assert temporary.isascii() and temporary.isalnum()
        assert not set(temporary) & set("0O1lI")


def test_two_resets_give_different_passwords(client, db_session):
    create_user(client, db_session, EMAIL)

    first = reset_password(db_session, EMAIL)
    second = reset_password(db_session, EMAIL)

    assert first != second
    assert login(client, db_session, first).status_code == 401
    assert login(client, db_session, second).status_code == 200


def test_email_is_normalized_as_in_the_registration(client, db_session):
    create_user(client, db_session, EMAIL)

    temporary = reset_password(db_session, "  Cliente@EXAMPLE.com ")

    assert login(client, db_session, temporary).status_code == 200


@pytest.mark.parametrize("how", UNUSABLE)
def test_only_active_accounts_can_be_reset(client, db_session, engine, how):
    create_user(client, db_session, EMAIL)
    email = make_account_unusable(client, engine, how)
    before = read_users(engine)

    with pytest.raises(NoActiveAccountError):
        reset_password(db_session, email)

    db_session.commit()  # Anything left pending would be saved here.
    assert read_users(engine) == before


def test_account_deleted_during_the_reset_is_not_touched(
    client, db_session, engine, monkeypatch
):
    create_user(client, db_session, EMAIL)
    real_lock = account.lock_active_user

    def deactivate_then_lock(db, user_id):
        # Another connection commits after the account was found, before the lock.
        with engine.begin() as conn:
            conn.execute(text("UPDATE users SET active = false"))
        real_lock(db, user_id)

    monkeypatch.setattr(account, "lock_active_user", deactivate_then_lock)
    before = read_users(engine)

    with pytest.raises(NoActiveAccountError):
        reset_password(db_session, EMAIL)

    db_session.commit()
    after = read_users(engine)
    assert after[0].active is False
    assert after[0].password_hash == before[0].password_hash


@pytest.mark.parametrize("role", ["client", "barber", "admin"])
def test_every_role_can_be_reset(client, db_session, role):
    create_user(client, db_session, EMAIL, role=role)

    temporary = reset_password(db_session, EMAIL)

    assert login(client, db_session, temporary).status_code == 200


def test_the_temporary_password_can_be_changed_by_its_owner(client, db_session):
    create_user(client, db_session, EMAIL)
    temporary = reset_password(db_session, EMAIL)
    token = login(client, db_session, temporary).json()["access_token"]

    response = client.post(
        "/auth/me/password",
        json={"current_password": temporary, "new_password": "a-different-passphrase-42"},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 204
    assert login(client, db_session, "a-different-passphrase-42").status_code == 200
    assert login(client, db_session, temporary).status_code == 401
