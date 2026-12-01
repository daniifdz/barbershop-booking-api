import pytest

from sqlalchemy import update

from app.models import User

USER = {
    "email": "daniel@example.com",
    "password": "mi-clave-de-prueba-123",
    "full_name": "Daniel Prueba",
    "phone": "600123456",
}
    
SERVICE = {"name": "Corte", "duration_minutes": 30, "price": "10.00"}


def token_for_role(client, db_session, role: str) -> str:
    client.post("/auth/register", json=USER)
    db_session.execute(
        update(User).where(User.email == USER["email"]).values(role=role)
    )
    db_session.commit()
    response = client.post(
        "/auth/login",
        json={"email": USER["email"], "password": USER["password"]},
    )
    return response.json()["access_token"]


def test_create_service_as_admin_returns_201(client, db_session):
    token = token_for_role(client, db_session, "admin")

    response = client.post(
        "/services", json=SERVICE, headers={"Authorization": f"Bearer {token}"}
    )   

    assert response.status_code == 201, response.json()    
    body = response.json()
    assert body["name"] == "Corte"
    assert body["price"] == "10.00"
    assert body["active"] is True
    assert "id" in body


def test_create_service_as_client_returns_403(client, db_session):
    token = token_for_role(client, db_session, "client")

    response = client.post(
        "/services", json=SERVICE, headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 403
    

def test_create_service_without_token_returns_401(client):
    response = client.post("/services", json=SERVICE)

    assert response.status_code == 401
    
@pytest.mark.parametrize(
    "payload",
    [
        {**SERVICE, "price": "-1.00"},
        {**SERVICE, "duration_minutes": 0},
        {**SERVICE, "name": ""},
        {**SERVICE, "price": "12.345"},
        {**SERVICE, "unknown_field": "x"},
    ],
)
def test_create_service_with_invalid_data_returns_422(client, db_session, payload):
    token = token_for_role(client, db_session, "admin")

    response = client.post(
        "/services", json=payload, headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 422