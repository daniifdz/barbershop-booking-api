from datetime import datetime
from decimal import Decimal

import pytest
from sqlalchemy import select, update

from app.models import Appointment, Barber, Service, User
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
    assert response.json()["detail"] == "barber not found"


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
    assert response.json()["detail"] == "barber not found"


def test_unknown_service_returns_404(client, db_session):
    barber_id, headers = setup_barber_and_client(client, db_session)

    response = client.post(
        "/appointments", json=make_body(barber_id, 9999), headers=headers
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "service not found"

def test_inactive_service_returns_404(client, db_session):
    barber_id, headers = setup_barber_and_client(client, db_session)
    service = make_service(db_session, active=False)

    response = client.post(
        "/appointments", json=make_body(barber_id, service.id), headers=headers
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "service not found"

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


def set_schedule(client, barber_id, days):
    admin_headers = auth_headers(client, "admin@example.com")
    response = client.put(
        f"/barbers/{barber_id}/schedule", json={"days": days}, headers=admin_headers
    )
    assert response.status_code == 200


def make_day(weekday, start_time, end_time):
    return {"weekday": weekday, "start_time": start_time, "end_time": end_time}


def test_barber_without_schedule_returns_422(client, db_session):
    barber_id, headers = setup_barber_and_client(client, db_session)
    service = make_service(db_session)
    set_schedule(client, barber_id, [])

    response = client.post(
        "/appointments", json=make_body(barber_id, service.id), headers=headers
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "outside barber schedule"


def test_day_without_schedule_returns_422(client, db_session):
    barber_id, headers = setup_barber_and_client(client, db_session)
    service = make_service(db_session)
    set_schedule(client, barber_id, [make_day(1, "09:00", "18:00")])

    response = client.post(
        "/appointments", json=make_body(barber_id, service.id), headers=headers
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "outside barber schedule"


def test_outside_working_hours_returns_422(client, db_session):
    barber_id, headers = setup_barber_and_client(client, db_session)
    service = make_service(db_session)
    set_schedule(client, barber_id, [make_day(0, "12:00", "18:00")])

    response = client.post(
        "/appointments", json=make_body(barber_id, service.id), headers=headers
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "outside barber schedule"


def test_create_appointment_returns_201(client, db_session):
    barber_id, headers = setup_barber_and_client(client, db_session)
    service = make_service(db_session)
    set_schedule(client, barber_id, [make_day(0, "09:00", "18:00")])

    response = client.post(
        "/appointments", json=make_body(barber_id, service.id), headers=headers
    )

    assert response.status_code == 201
    appointment = response.json()
    assert datetime.fromisoformat(appointment["ends_at"]) == datetime.fromisoformat(
        "2030-01-07T10:30:00+00:00"
    )
    assert appointment["status"] == "confirmed"


def test_weekday_is_taken_from_shop_timezone(client, db_session):
    barber_id, headers = setup_barber_and_client(client, db_session)
    service = make_service(db_session)
    set_schedule(client, barber_id, [make_day(0, "00:00", "08:00")])
    body = make_body(barber_id, service.id)
    # domingo en UTC, lunes a las 00:30 en Madrid
    body["starts_at"] = "2030-01-06T23:30:00+00:00"

    response = client.post("/appointments", json=body, headers=headers)

    assert response.status_code == 201
    assert response.json()["status"] == "confirmed"


def setup_bookable(client, db_session):
    barber_id, headers = setup_barber_and_client(client, db_session)
    service = make_service(db_session)
    set_schedule(client, barber_id, [make_day(0, "09:00", "18:00")])
    return make_body(barber_id, service.id), headers


def test_overlap_with_another_client_returns_409(client, db_session):
    body, headers = setup_bookable(client, db_session)
    create_user(client, db_session, "otro@example.com")
    other_headers = auth_headers(client, "otro@example.com")
    first = client.post("/appointments", json=body, headers=headers)
    assert first.status_code == 201

    response = client.post("/appointments", json=body, headers=other_headers)

    assert response.status_code == 409
    assert response.json()["detail"] == "slot already taken"


def test_consecutive_appointments_are_allowed(client, db_session):
    body, headers = setup_bookable(client, db_session)
    next_body = {**body, "starts_at": "2030-01-07T10:30:00+00:00"}

    first = client.post("/appointments", json=body, headers=headers)
    second = client.post("/appointments", json=next_body, headers=headers)

    assert first.status_code == 201
    assert second.status_code == 201
    assert datetime.fromisoformat(first.json()["ends_at"]) == datetime.fromisoformat(
        second.json()["starts_at"]
    )


@pytest.mark.parametrize(
    "field, value",
    [
        ("ends_at", "2030-01-07T10:30:00+00:00"),
        ("status", "confirmed"),
        ("user_id", 1),
    ],
)
def test_server_managed_field_returns_422(client, db_session, field, value):
    body, headers = setup_bookable(client, db_session)
    body[field] = value

    response = client.post("/appointments", json=body, headers=headers)

    assert response.status_code == 422
    error = response.json()["detail"][0]
    assert error["type"] == "extra_forbidden"
    assert error["loc"] == ["body", field]


def test_appointment_belongs_to_authenticated_user(client, db_session):
    body, headers = setup_bookable(client, db_session)
    client_id = db_session.scalar(
        select(User.id).where(User.email == "cliente@example.com")
    )

    response = client.post("/appointments", json=body, headers=headers)

    assert response.status_code == 201
    db_session.expire_all()
    appointment = db_session.get(Appointment, response.json()["id"])
    assert appointment.user_id == client_id