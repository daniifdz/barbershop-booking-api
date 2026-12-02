from sqlalchemy import update

from app.models import User, Barber

import pytest

PASSWORD = "mi-clave-de-prueba-123"


def create_user(client, db_session, email: str, role: str = "client") -> int:
    response = client.post(
        "/auth/register",
        json={
            "email": email,
            "password": PASSWORD,
            "full_name": "Test User",
            "phone": "600123456",
        },
    )
    user_id = response.json()["id"]
    if role != "client":
        db_session.execute(update(User).where(User.id == user_id).values(role=role))
        db_session.commit()
    return user_id


def auth_headers(client, email: str) -> dict:
    response = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_admin_creates_barber_and_promotes_user(client, db_session):
    create_user(client, db_session, "admin@example.com", role="admin")
    target_id = create_user(client, db_session, "barber@example.com")
    headers = auth_headers(client, "admin@example.com")

    response = client.post(
        "/barbers",
        json={"user_id": target_id, "display_name": "Dani"},
        headers=headers,
    )

    assert response.status_code == 201
    body = response.json()
    assert body["display_name"] == "Dani"
    assert "id" in body
    assert "user_id" not in body
    db_session.expire_all()
    assert db_session.get(User, target_id).role == "barber"


def test_list_barbers_is_public_and_hides_user_id(client, db_session):
    create_user(client, db_session, "admin@example.com", role="admin")
    target_id = create_user(client, db_session, "barber@example.com")
    headers = auth_headers(client, "admin@example.com")
    client.post(
        "/barbers",
        json={"user_id": target_id, "display_name": "Dani"},
        headers=headers,
    )

    response = client.get("/barbers")

    assert response.status_code == 200
    body = response.json()
    assert [b["display_name"] for b in body] == ["Dani"]
    assert "user_id" not in body[0]
    
def test_create_barber_with_unknown_user_returns_404(client, db_session):
    create_user(client, db_session, "admin@example.com", role="admin")
    headers = auth_headers(client, "admin@example.com")

    response = client.post(
        "/barbers",
        json={"user_id": 9999, "display_name":"Dani"},
        headers=headers,   
    )

    assert response.status_code==404
    
    
def test_create_barber_twice_returns_409(client, db_session):

    create_user(client, db_session, "admin@example.com", role="admin")
    target_id = create_user(client, db_session, "barber@example.com")
    headers = auth_headers(client, "admin@example.com")
    
    client.post(
        "/barbers",
        json={"user_id": target_id, "display_name":"Dani"},
        headers=headers,   
    )   

    response = client.post(
        "/barbers",
        json={"user_id": target_id, "display_name":"Dani"},
        headers=headers,   
    )
    assert response.status_code == 409
    
    

def test_client_cannot_create_barber_returns_403(client, db_session):
    create_user(client, db_session, "user@example.com", role="client")
    headers = auth_headers(client, "user@example.com")

    response = client.post(
        "/barbers",
        json={"user_id": 9999, "display_name":"Dani"},
        headers=headers
    )

    assert response.status_code == 403


def test_create_barber_without_token_returns_401(client):
    response = client.post(
        "/barbers",
        json={"user_id":9999, "display_name":"Dani"}
    )

    assert response.status_code==401
    


@pytest.mark.parametrize(
    "payload",
    [
        {"user_id":1, "display_name":""},
        {"user_id":0, "display_name":"Dani"},  
        {"user_id":1, "display_name":"Dani", "unknown_field": "x"},
    ],
)
def test_create_barber_with_invalid_data_returns_422(client, db_session, payload):
    create_user(client, db_session, "admin@example.com",role="admin")
    headers = auth_headers(client, "admin@example.com")

    response = client.post("/barbers", json = payload, headers = headers)
    

    assert response.status_code==422
    
    


def test_inactive_barber_is_not_listed(client, db_session):
    # preparar: admin, un cliente, la cabecera, y el barbero creado por la API
    create_user(client, db_session, "admin@example.com",role="admin")
    target_id = create_user(client, db_session, "barber@example.com")
    headers = auth_headers(client, "admin@example.com")
    
    
    client.post(
        "/barbers",
        json={"user_id": target_id, "display_name":"Dani"},
        headers=headers,   
    )  
    
    

    db_session.execute(update(Barber).where(Barber.user_id == target_id).values(active=False))
    db_session.commit()

    response = client.get("/barbers")

    assert response.status_code==200
    assert response.json() == []
    
    