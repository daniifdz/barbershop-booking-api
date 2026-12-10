from datetime import datetime, timedelta, timezone

import jwt
import pytest
from sqlalchemy import delete

from app.config import get_settings
from app.models import User


USER = {
    "email": "daniel@example.com",
    "password": "mi-clave-de-prueba-123",
    "full_name": "Daniel Prueba",
    "phone": "600123456",
}


def register_and_login(client) -> str:
    client.post("/auth/register", json=USER)
    response = client.post(
        "/auth/login",
        json={"email": USER["email"], "password": USER["password"]},
    )
    return response.json()["access_token"]


def test_me_without_token_returns_401(client):
    response = client.get("/auth/me")

    assert response.status_code == 401
    assert response.json() == {"detail": "invalid or missing token"}


def test_me_with_valid_token_returns_user(client):
    token = register_and_login(client)

    response = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 200
    body = response.json()
    assert body["email"] == USER["email"]
    assert body["role"] == "client"
    assert "password" not in body
    assert "password_hash" not in body
    
@pytest.mark.parametrize(
    "header",
    ["Bearer abc", "Bearer abc.def.ghi", "Basic abc", "abc"],
)
def test_me_with_malformed_token_returns_401(client, header):
    response = client.get("/auth/me", headers={"Authorization": header})

    assert response.status_code == 401

def test_me_with_token_of_deleted_user_returns_401(client, db_session):
    token = register_and_login(client)
    
    db_session.execute(delete(User))
    db_session.commit()
    
    response = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401


@pytest.mark.parametrize("sub", ["abc", "2147483648"])
def test_me_with_unusable_sub_returns_401(client, sub):
    token = jwt.encode(
        {"sub": sub, "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
        get_settings().jwt_secret_key,
        algorithm="HS256",
    )

    response = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401
    assert response.json() == {"detail": "invalid or missing token"}
