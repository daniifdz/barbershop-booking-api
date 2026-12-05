from datetime import datetime

from tests.helpers import (
    create_user,
    make_appointment,
    setup_client_context,
)


def test_my_appointments_only_returns_own(client, db_session):
    client_id, barber_id, service_id, headers = setup_client_context(client, db_session)
    other_id = create_user(client, db_session, "otro@example.com")
    mine = make_appointment(db_session, client_id, barber_id, service_id)
    make_appointment(
        db_session, other_id, barber_id, service_id, "2030-01-07T11:00:00+00:00"
    )

    response = client.get("/appointments/me", headers=headers)

    assert response.status_code == 200
    [item] = response.json()
    assert item["id"] == mine.id
    assert item["barber_id"] == barber_id
    assert item["service_id"] == service_id
    assert item["status"] == "confirmed"
    assert datetime.fromisoformat(item["starts_at"]) == datetime.fromisoformat(
        "2030-01-07T10:00:00+00:00"
    )
    assert datetime.fromisoformat(item["ends_at"]) == datetime.fromisoformat(
        "2030-01-07T10:30:00+00:00"
    )


def test_my_appointments_are_ordered_by_start(client, db_session):
    client_id, barber_id, service_id, headers = setup_client_context(client, db_session)
    later = make_appointment(
        db_session, client_id, barber_id, service_id, "2030-01-14T10:00:00+00:00"
    )
    earlier = make_appointment(db_session, client_id, barber_id, service_id)

    response = client.get("/appointments/me", headers=headers)

    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [earlier.id, later.id]


def test_my_appointments_include_cancelled(client, db_session):
    client_id, barber_id, service_id, headers = setup_client_context(client, db_session)
    cancelled = make_appointment(
        db_session, client_id, barber_id, service_id, status="cancelled"
    )

    response = client.get("/appointments/me", headers=headers)

    assert response.status_code == 200
    assert [(item["id"], item["status"]) for item in response.json()] == [
        (cancelled.id, "cancelled")
    ]


def test_my_appointments_returns_empty_list(client, db_session):
    _, barber_id, service_id, headers = setup_client_context(client, db_session)
    other_id = create_user(client, db_session, "otro@example.com")
    make_appointment(db_session, other_id, barber_id, service_id)

    response = client.get("/appointments/me", headers=headers)

    assert response.status_code == 200
    assert response.json() == []


def test_my_appointments_without_token_returns_401(client):
    response = client.get("/appointments/me")

    assert response.status_code == 401
    assert response.json()["detail"] == "invalid or missing token"
