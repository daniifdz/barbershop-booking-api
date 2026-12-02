import pytest

from tests.helpers import auth_headers, create_user

SERVICE = {"name": "Corte", "duration_minutes": 30, "price": "10.00"}


def test_create_service_as_admin_returns_201(client, db_session):
    create_user(client, db_session, "admin@example.com", role="admin")
    headers = auth_headers(client, "admin@example.com")
    response = client.post(
        "/services", json=SERVICE, headers=headers
    )   

    assert response.status_code == 201, response.json()    
    body = response.json()
    assert body["name"] == "Corte"
    assert body["price"] == "10.00"
    assert body["active"] is True
    assert "id" in body


def test_create_service_as_client_returns_403(client, db_session):
    create_user(client, db_session, "client@example.com")
    headers = auth_headers(client, "client@example.com")
    response = client.post(
        "/services", json=SERVICE, headers=headers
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
    create_user(client, db_session, "admin@example.com", role="admin")
    headers=auth_headers(client, "admin@example.com")
    response = client.post(
        "/services", json=payload, headers=headers
    )

    assert response.status_code == 422