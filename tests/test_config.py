import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import get_database_url, get_settings
from app.database import get_engine
from app.main import app


#monkeypatch: herramienta de pytest que cambia una variable de entorno solo durante ese test
#la devuelve a su estado original al terminar
def test_settings_read_database_url(monkeypatch):
    url = "postgresql+psycopg://user:pass@db:5432/testdb"
    monkeypatch.setenv("DATABASE_URL", url)
    
    assert get_settings().database_url == url


@pytest.mark.parametrize("secret", ["short-secret", "x" * 31, "change-me"])
def test_weak_jwt_secret_is_rejected_without_printing_it(monkeypatch, secret):
    monkeypatch.setenv("JWT_SECRET_KEY", secret)

    with pytest.raises(ValidationError) as error:
        get_settings()

    assert "jwt_secret_key" in str(error.value)
    assert secret not in str(error.value)
    assert secret not in repr(error.value)


def test_jwt_secret_of_32_characters_is_accepted(monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "x" * 32)

    assert get_settings().jwt_secret_key == "x" * 32


@pytest.mark.parametrize("algorithm", ["none", "HS512", "RS256"])
def test_jwt_algorithm_other_than_hs256_is_rejected(monkeypatch, algorithm):
    monkeypatch.setenv("JWT_ALGORITHM", algorithm)

    with pytest.raises(ValidationError, match="jwt_algorithm"):
        get_settings()


def test_app_does_not_start_with_a_weak_jwt_secret(monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "change-me")

    # Entering the client runs the application startup.
    with pytest.raises(ValidationError, match="jwt_secret_key"), TestClient(app):
        pass


def test_app_does_not_start_without_the_jwt_secret(monkeypatch):
    monkeypatch.delenv("JWT_SECRET_KEY")

    # Entering the client runs the application startup.
    with pytest.raises(ValidationError, match="jwt_secret_key"), TestClient(app):
        pass


def test_booking_horizon_defaults_to_90_days():
    assert get_settings().booking_horizon_days == 90


@pytest.mark.parametrize("days", ["1", "365"])
def test_booking_horizon_accepts_limits(monkeypatch, days):
    monkeypatch.setenv("BOOKING_HORIZON_DAYS", days)

    assert get_settings().booking_horizon_days == int(days)


@pytest.mark.parametrize("days", ["0", "366", "-1", "noventa", "1.5", ""])
def test_app_does_not_start_with_an_invalid_booking_horizon(monkeypatch, days):
    monkeypatch.setenv("BOOKING_HORIZON_DAYS", days)

    with pytest.raises(ValidationError, match="booking_horizon_days"), TestClient(app):
        pass


def test_engine_does_not_need_the_jwt_secret(monkeypatch):
    # Administration scripts connect without the API's signing key.
    monkeypatch.delenv("JWT_SECRET_KEY")
    get_engine.cache_clear()

    try:
        assert get_engine().url.host == "localhost"
    finally:
        get_engine.cache_clear()


def test_missing_database_url_is_an_error(monkeypatch):
    monkeypatch.delenv("DATABASE_URL")

    with pytest.raises(ValidationError, match="database_url"):
        get_database_url()
