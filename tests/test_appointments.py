from decimal import Decimal

from sqlalchemy import update

from app.models import Barber, Service
from tests.helpers import auth_headers, create_barber, create_user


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


def test_unknown_barber_returns_404(client, db_session):
    _, headers = setup_barber_and_client(client, db_session)
    service = make_service(db_session)

    response = client.post(
        "/appointments", json=make_body(9999, service.id), headers=headers
    )

    assert response.status_code == 404


def test_inactive_barber_returns_404(client, db_session):
    barber_id, headers = setup_barber_and_client(client, db_session)
    service = make_service(db_session)
    db_session.execute(
        update(Barber).where(Barber.id == barber_id).values(active=False)
    )
    db_session.commit()

    response = client.post(
        "/appointments", json=make_body(barber_id, service.id), headers=headers
    )

    assert response.status_code == 404


def test_unknown_service_returns_404(client, db_session):
    barber_id, headers = setup_barber_and_client(client, db_session)

    response = client.post(
        "/appointments", json=make_body(barber_id, 9999), headers=headers
    )

    assert response.status_code == 404


def test_inactive_service_returns_404(client, db_session):
    barber_id, headers = setup_barber_and_client(client, db_session)
    service = make_service(db_session, active=False)

    response = client.post(
        "/appointments", json=make_body(barber_id, service.id), headers=headers
    )

    assert response.status_code == 404


def test_no_token_returns_401(client):
    response = client.post("/appointments", json=make_body(1, 1))

    assert response.status_code == 401


def test_past_appointment_returns_422(client, db_session):
    barber_id, headers = setup_barber_and_client(client, db_session)
    service = make_service(db_session)
    body = make_body(barber_id, service.id)
    body["starts_at"] = "2020-01-06T10:00:00+00:00"

    response = client.post("/appointments", json=body, headers=headers)

    assert response.status_code == 422
    assert response.json()["detail"] == "appointment must be in the future"