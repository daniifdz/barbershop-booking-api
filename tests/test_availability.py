import pytest
from sqlalchemy import update

from app.models import Appointment, Barber
from tests.test_appointments import (
    make_body,
    make_day,
    make_service,
    set_schedule,
    setup_barber_and_client,
)


def get_availability(client, barber_id, service_id, date="2030-01-07"):
    return client.get(
        f"/barbers/{barber_id}/availability",
        params={"date": date, "service_id": service_id},
    )


def setup_working_monday(client, db_session):
    barber_id, headers = setup_barber_and_client(client, db_session)
    service = make_service(db_session)
    set_schedule(client, barber_id, [make_day(0, "10:00", "12:00")])
    return barber_id, service.id, headers


def test_unknown_barber_returns_404(client, db_session):
    service = make_service(db_session)

    response = get_availability(client, 9999, service.id)

    assert response.status_code == 404
    assert response.json()["detail"] == "barber not found"


def test_inactive_barber_returns_404(client, db_session):
    barber_id, service_id, _ = setup_working_monday(client, db_session)
    db_session.execute(
        update(Barber).where(Barber.id == barber_id).values(active=False)
    )
    db_session.commit()

    response = get_availability(client, barber_id, service_id)

    assert response.status_code == 404
    assert response.json()["detail"] == "barber not found"


def test_unknown_service_returns_404(client, db_session):
    barber_id, _ = setup_barber_and_client(client, db_session)

    response = get_availability(client, barber_id, 9999)

    assert response.status_code == 404
    assert response.json()["detail"] == "service not found"


def test_inactive_service_returns_404(client, db_session):
    barber_id, _ = setup_barber_and_client(client, db_session)
    service = make_service(db_session, active=False)

    response = get_availability(client, barber_id, service.id)

    assert response.status_code == 404
    assert response.json()["detail"] == "service not found"


@pytest.mark.parametrize(
    "date, error_type",
    [("2101-01-01", "less_than_equal"), ("1999-12-31", "greater_than_equal")],
)
def test_date_out_of_range_returns_422(client, db_session, date, error_type):
    barber_id, service_id, _ = setup_working_monday(client, db_session)

    response = get_availability(client, barber_id, service_id, date=date)

    assert response.status_code == 422
    error = response.json()["detail"][0]
    assert error["type"] == error_type
    assert error["loc"] == ["query", "date"]


def test_day_without_schedule_returns_empty_list(client, db_session):
    barber_id, service_id, _ = setup_working_monday(client, db_session)

    response = get_availability(client, barber_id, service_id, date="2030-01-08")

    assert response.status_code == 200
    assert response.json() == {
        "date": "2030-01-08",
        "service_id": service_id,
        "slots": [],
    }


def test_confirmed_appointment_removes_slot(client, db_session):
    barber_id, service_id, headers = setup_working_monday(client, db_session)
    # 10:00 UTC son las 11:00 en Madrid
    created = client.post(
        "/appointments", json=make_body(barber_id, service_id), headers=headers
    )
    assert created.status_code == 201

    response = get_availability(client, barber_id, service_id)

    assert response.status_code == 200
    assert response.json() == {
        "date": "2030-01-07",
        "service_id": service_id,
        "slots": [
            "2030-01-07T09:00:00Z",
            "2030-01-07T09:30:00Z",
            "2030-01-07T10:30:00Z",
        ],
    }


def test_cancelled_appointment_does_not_remove_slot(client, db_session):
    barber_id, service_id, headers = setup_working_monday(client, db_session)
    created = client.post(
        "/appointments", json=make_body(barber_id, service_id), headers=headers
    )
    assert created.status_code == 201
    db_session.execute(
        update(Appointment)
        .where(Appointment.id == created.json()["id"])
        .values(status="cancelled")
    )
    db_session.commit()

    response = get_availability(client, barber_id, service_id)

    assert response.status_code == 200
    assert response.json() == {
        "date": "2030-01-07",
        "service_id": service_id,
        "slots": [
            "2030-01-07T09:00:00Z",
            "2030-01-07T09:30:00Z",
            "2030-01-07T10:00:00Z",
            "2030-01-07T10:30:00Z",
        ],
    }
