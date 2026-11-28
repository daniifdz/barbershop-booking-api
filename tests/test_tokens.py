from app.security import create_access_token, decode_access_token

import pytest
import jwt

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