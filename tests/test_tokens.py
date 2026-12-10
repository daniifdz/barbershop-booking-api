from datetime import datetime, timedelta, timezone

from app.config import get_settings
from app.security import create_access_token, decode_access_token

import pytest
import jwt


def sign(payload: dict) -> str:
    settings = get_settings()
    return jwt.encode(payload, settings.jwt_secret_key, algorithm="HS256")


def in_five_minutes() -> datetime:
    return datetime.now(timezone.utc) + timedelta(minutes=5)


def test_token_contains_the_user_id():
    token = create_access_token(42)

    payload = decode_access_token(token)

    assert payload["sub"] == "42"
    
    
def test_expired_token_is_rejected(monkeypatch):
    monkeypatch.setenv("ACCESS_TOKEN_EXPIRE_MINUTES", "-1")
    token = create_access_token(42)
    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(token)
    
    
    
def test_token_signed_with_another_key_is_rejected(monkeypatch):
    token = create_access_token(42)
    monkeypatch.setenv("JWT_SECRET_KEY", "another-secret-key-only-for-tests-9876543210")

    with pytest.raises(jwt.InvalidSignatureError):
        decode_access_token(token)


@pytest.mark.parametrize("claim", ["exp", "sub"])
def test_token_without_a_required_claim_is_rejected(claim):
    payload = {"sub": "42", "exp": in_five_minutes()}
    del payload[claim]

    with pytest.raises(jwt.MissingRequiredClaimError):
        decode_access_token(sign(payload))


def test_token_records_when_it_was_issued():
    before = int(datetime.now(timezone.utc).timestamp())

    payload = decode_access_token(create_access_token(42))

    assert before <= payload["iat"] <= datetime.now(timezone.utc).timestamp()
