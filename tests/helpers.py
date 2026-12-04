from decimal import Decimal

from sqlalchemy import update

from app.models import Service, User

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


def create_barber(client, admin_headers: dict, user_id: int, display_name: str = "Dani") -> int:
    response = client.post(
        "/barbers",
        json={"user_id": user_id, "display_name": display_name},
        headers=admin_headers,
    )
    return response.json()["id"]


def make_body(barber_id, service_id):
    return {
        "barber_id": barber_id,
        "service_id": service_id,
        "starts_at": "2030-01-07T10:00:00+00:00",
    }


def make_service(db_session, active=True):
    service = Service(
        name="Corte", duration_minutes=30, price=Decimal("10.00"), active=active
    )
    db_session.add(service)
    db_session.commit()
    return service


def setup_barber_and_client(client, db_session):
    create_user(client, db_session, "admin@example.com", role="admin")
    admin_headers = auth_headers(client, "admin@example.com")
    barber_user_id = create_user(client, db_session, "pedro@example.com")
    barber_id = create_barber(client, admin_headers, barber_user_id, "Pedro")
    create_user(client, db_session, "cliente@example.com")
    client_headers = auth_headers(client, "cliente@example.com")
    return barber_id, client_headers


def set_schedule(client, barber_id, days):
    admin_headers = auth_headers(client, "admin@example.com")
    response = client.put(
        f"/barbers/{barber_id}/schedule", json={"days": days}, headers=admin_headers
    )
    assert response.status_code == 200


def make_day(weekday, start_time, end_time):
    return {"weekday": weekday, "start_time": start_time, "end_time": end_time}