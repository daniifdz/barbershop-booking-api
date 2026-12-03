from sqlalchemy import update

from app.models import User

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