import logging

import pytest
from sqlalchemy import text

from app import account
from app.account import NoActiveAccountError, reset_password
from app.database import get_engine, get_session_factory
from app.reset_password import main
from app.schemas.user import UserCreate
from tests.helpers import PASSWORD, auth_headers, create_user

EMAIL = "cliente@example.com"


@pytest.fixture
def script_db(engine, db_session, monkeypatch):
    """Point the script's own connection at the test database."""
    monkeypatch.setenv("DATABASE_URL", engine.url.render_as_string(hide_password=False))
    get_engine.cache_clear()
    get_session_factory.cache_clear()
    yield
    if get_engine.cache_info().currsize:
        get_engine().dispose()
    get_engine.cache_clear()
    get_session_factory.cache_clear()


@pytest.fixture
def answer(monkeypatch):
    """Set what the admin types when asked to confirm."""

    def set_answer(value):
        def fake_input(prompt=""):
            print(prompt)
            if isinstance(value, type):
                raise value
            return value

        monkeypatch.setattr("builtins.input", fake_input)

    return set_answer


def login(client, db_session, password, email=EMAIL):
    db_session.rollback()  # The script commits from another session.
    return client.post("/auth/login", json={"email": email, "password": password})


def read_users(engine):
    # Plain SQL on its own connection, so cached objects cannot hide what is stored.
    with engine.connect() as conn:
        return conn.execute(text("SELECT * FROM users ORDER BY id")).all()


def temporary_password_in(output: str) -> str:
    lines = [line for line in output.splitlines() if line.startswith("Temporary password: ")]
    assert len(lines) == 1
    return lines[0].removeprefix("Temporary password: ")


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


def test_script_resets_after_confirmation(client, db_session, script_db, answer, capsys):
    user_id = create_user(client, db_session, EMAIL)
    answer(" CLIENTE@example.com ")

    assert main([" Cliente@Example.com"]) == 0

    output = capsys.readouterr()
    temporary = temporary_password_in(output.out)
    assert login(client, db_session, temporary).status_code == 200
    assert temporary not in output.err
    assert f"id {user_id}" in output.out


def test_script_shows_the_target_before_asking_and_no_credentials(
    client, db_session, engine, script_db, monkeypatch, capsys
):
    user_id = create_user(client, db_session, EMAIL)
    shown = []

    def fake_input(prompt=""):
        shown.append(capsys.readouterr().out)
        return ""

    monkeypatch.setattr("builtins.input", fake_input)

    main([EMAIL])

    assert f"Server: {engine.url.host}\n" in shown[0]
    assert f"Database: {engine.url.database}\n" in shown[0]
    assert f"Account: id {user_id}, 'Test User'\n" in shown[0]
    # The test user and password are plain words, so look for them as URL parts.
    assert f"{engine.url.username}:" not in shown[0]
    assert "@" not in shown[0]


def test_script_escapes_control_characters_in_the_name(
    client, db_session, engine, script_db, answer, capsys
):
    # Anyone can register, so a name must not be able to redraw the terminal.
    create_user(client, db_session, EMAIL)
    with engine.begin() as conn:
        conn.execute(text("UPDATE users SET full_name = :name"), {"name": "José\x1b[2J\nServer: x"})
    answer("")

    main([EMAIL])

    output = capsys.readouterr().out
    assert "José" in output
    assert "\x1b" not in output
    assert "\nServer: x" not in output


@pytest.mark.parametrize(
    "typed",
    ["", "yes", "otro@example.com", EOFError, KeyboardInterrupt],
    ids=["empty", "yes", "other-email", "no-input", "ctrl-c"],
)
def test_script_without_the_right_confirmation_changes_nothing(
    client, db_session, engine, script_db, answer, capsys, typed
):
    create_user(client, db_session, EMAIL)
    create_user(client, db_session, "otro@example.com")
    before = read_users(engine)
    answer(typed)

    assert main([EMAIL]) == 1

    output = capsys.readouterr()
    assert "Temporary password" not in output.out
    assert "nothing was changed" in output.err
    assert read_users(engine) == before


@pytest.mark.parametrize("how", UNUSABLE)
def test_script_fails_for_an_account_that_is_not_active(
    client, db_session, engine, script_db, monkeypatch, capsys, how
):
    create_user(client, db_session, EMAIL)
    email = make_account_unusable(client, engine, how)
    before = read_users(engine)
    monkeypatch.setattr("builtins.input", lambda *_: pytest.fail("must not ask to confirm"))

    assert main([email]) == 1

    output = capsys.readouterr()
    assert "no active account" in output.err
    assert "Temporary password" not in output.out
    assert read_users(engine) == before


def test_logs_have_the_user_id_but_not_the_password_or_the_email(
    client, db_session, script_db, answer, capsys, caplog
):
    user_id = create_user(client, db_session, EMAIL)
    answer(EMAIL)
    caplog.clear()
    # INFO everywhere, as in production; DEBUG for the app's own loggers.
    caplog.set_level(logging.INFO)
    caplog.set_level(logging.DEBUG, logger="app")

    assert main([EMAIL]) == 0

    temporary = temporary_password_in(capsys.readouterr().out)
    assert f"user {user_id}" in caplog.text
    assert temporary not in caplog.text
    assert EMAIL not in caplog.text


@pytest.mark.parametrize(
    "url",
    [
        None,
        "SENTINEL-5b1e",
        "postgresql+psycopg2://SENTINEL-5b1e:SENTINEL-5b1e@localhost/x",
        "postgresql+psycopg://SENTINEL-5b1e:SENTINEL-5b1e@localhost:1/x?connect_timeout=2",
    ],
    ids=["missing", "not-a-url", "no-driver", "unreachable"],
)
def test_script_connection_errors_are_clear_and_have_no_credentials(
    script_db, monkeypatch, capsys, url
):
    if url is None:
        monkeypatch.delenv("DATABASE_URL")
    else:
        monkeypatch.setenv("DATABASE_URL", url)

    assert main([EMAIL]) == 1

    output = capsys.readouterr()
    assert "error: " in output.err
    assert "SENTINEL" not in output.out + output.err


def test_script_does_not_show_the_database_user_when_the_login_is_rejected(
    engine, script_db, monkeypatch, capsys
):
    # PostgreSQL's own message names the user, so it must not be printed.
    url = engine.url.set(username="SENTINEL-5b1e", password="SENTINEL-5b1e")
    url = url.update_query_dict({"connect_timeout": "5"})
    monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))

    assert main([EMAIL]) == 1

    output = capsys.readouterr()
    assert "database error (OperationalError)" in output.err
    assert "SENTINEL" not in output.out + output.err
