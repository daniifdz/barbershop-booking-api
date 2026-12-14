from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select, update

from app.models import Appointment, Barber, User
from tests.helpers import (
    auth_headers,
    create_user,
    make_body,
    make_day,
    make_service,
    set_schedule,
    setup_barber_and_client,
)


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


# 9999-12-31 es viernes. Cada valor desbordaba datetime en un cálculo distinto.
@pytest.mark.parametrize(
    "starts_at",
    [
        # el fin, al pasarlo a la hora local
        "9999-12-31T22:45:00+00:00",
        # el inicio, al pasarlo a la hora local
        "9999-12-31T23:00:00+00:00",
        # el fin, al sumar la duración
        "9999-12-31T23:59:59-12:00",
    ],
)
def test_appointment_at_end_of_calendar_returns_422(client, db_session, starts_at):
    barber_id, headers = setup_barber_and_client(client, db_session)
    service = make_service(db_session)
    set_schedule(client, barber_id, [make_day(4, "00:00", "23:59:59")])
    body = make_body(barber_id, service.id)
    body["starts_at"] = starts_at

    response = client.post("/appointments", json=body, headers=headers)

    assert response.status_code == 422


# Los límites son instantes en UTC: con otro offset cambia la fecha local, no el resultado.
# En Madrid ambos caen en la madrugada del sábado 2101-01-01.
def setup_end_of_range(client, db_session, starts_at):
    barber_id, headers = setup_barber_and_client(client, db_session)
    service = make_service(db_session)
    set_schedule(client, barber_id, [make_day(5, "00:00", "08:00")])
    body = make_body(barber_id, service.id)
    body["starts_at"] = starts_at
    return body, headers


@pytest.mark.parametrize(
    "starts_at", ["2100-12-31T23:59:59+00:00", "2101-01-01T13:59:59+14:00"]
)
def test_last_instant_of_date_range_returns_201(client, db_session, clock, starts_at):
    # Inside the booking horizon, so that only the date range is tested.
    clock.now = datetime(2100, 12, 1, tzinfo=timezone.utc)
    body, headers = setup_end_of_range(client, db_session, starts_at)

    response = client.post("/appointments", json=body, headers=headers)

    assert response.status_code == 201


@pytest.mark.parametrize(
    "starts_at", ["2101-01-01T00:00:00+00:00", "2100-12-31T12:00:00-12:00"]
)
def test_first_instant_after_date_range_returns_422(client, db_session, starts_at):
    body, headers = setup_end_of_range(client, db_session, starts_at)

    response = client.post("/appointments", json=body, headers=headers)

    assert response.status_code == 422
    error = response.json()["detail"][0]
    assert error["type"] == "less_than"
    assert error["loc"] == ["body", "starts_at"]


# make_body books Monday 2030-01-07 at 10:00 UTC; these tests move "now" around it.
BOOKED_AT = datetime(2030, 1, 7, 10, 0, tzinfo=timezone.utc)
DEFAULT_HORIZON = timedelta(days=90)


def book_at(client, db_session, starts_at: datetime):
    body, headers = setup_bookable(client, db_session)
    body["starts_at"] = starts_at.isoformat()
    return client.post("/appointments", json=body, headers=headers)


def test_appointment_inside_booking_horizon_returns_201(client, db_session, clock):
    clock.now = BOOKED_AT - timedelta(days=30)

    response = book_at(client, db_session, BOOKED_AT)

    assert response.status_code == 201


def test_appointment_exactly_at_booking_horizon_returns_201(client, db_session, clock):
    clock.now = BOOKED_AT - DEFAULT_HORIZON

    response = book_at(client, db_session, BOOKED_AT)

    assert response.status_code == 201


def test_appointment_one_second_after_booking_horizon_returns_422(
    client, db_session, clock
):
    clock.now = BOOKED_AT - DEFAULT_HORIZON

    response = book_at(client, db_session, BOOKED_AT + timedelta(seconds=1))

    assert response.status_code == 422
    assert response.json()["detail"] == "appointment is too far in the future"


def test_appointment_after_booking_horizon_is_not_saved(client, db_session, clock):
    clock.now = BOOKED_AT - timedelta(days=365)

    response = book_at(client, db_session, BOOKED_AT)

    assert response.status_code == 422
    db_session.expire_all()
    assert db_session.scalar(select(Appointment.id)) is None


def test_past_check_uses_the_same_clock(client, db_session, clock):
    clock.now = BOOKED_AT

    response = book_at(client, db_session, BOOKED_AT)

    assert response.status_code == 422
    assert response.json()["detail"] == "appointment must be in the future"


@pytest.mark.parametrize(
    "days_ahead, status_code", [(timedelta(days=7), 201), (timedelta(days=8), 422)]
)
def test_booking_horizon_is_read_from_settings(
    client, db_session, clock, monkeypatch, days_ahead, status_code
):
    monkeypatch.setenv("BOOKING_HORIZON_DAYS", "7")
    clock.now = BOOKED_AT - days_ahead

    response = book_at(client, db_session, BOOKED_AT)

    assert response.status_code == status_code
