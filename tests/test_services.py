import pytest

from tests.helpers import auth_headers, create_user, make_service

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
    
    
def test_list_services_returns_only_active_and_is_public(client, db_session):
    # Preparar
    make_service(db_session, name="Corte")
    make_service(db_session, name="Barba", active=False)

    # Actuar
    response = client.get("/services")

    # Comprobar
    assert response.status_code == 200
    names = [service["name"] for service in response.json()]
    assert names == ["Corte"]


def test_list_services_is_ordered_by_name(client, db_session):
    # Preparar
    make_service(db_session, name="Corte")
    make_service(db_session, name="Barba")

    # Actuar
    response = client.get("/services")

    # Comprobar
    names = [service["name"] for service in response.json()]
    assert names == ["Barba", "Corte"]


def test_list_services_empty(client):
    # Actuar
    response = client.get("/services")

    # Comprobar
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.parametrize("active", [True, False])
def test_create_service_with_taken_name_returns_409(client, db_session, active):
    create_user(client, db_session, "admin@example.com", role="admin")
    headers = auth_headers(client, "admin@example.com")
    make_service(db_session, name=SERVICE["name"], active=active)

    response = client.post("/services", json=SERVICE, headers=headers)

    assert response.status_code == 409
