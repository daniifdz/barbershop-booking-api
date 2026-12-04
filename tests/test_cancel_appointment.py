from tests.helpers import (
    auth_headers,
    create_barber,
    create_user,
    get_appointment_status,
    make_appointment,
    make_body,
    make_day,
    set_schedule,
    setup_client_context,
)


def setup_appointment(client, db_session, **fields):
    client_id, barber_id, service_id, headers = setup_client_context(client, db_session)
    appointment = make_appointment(
        db_session, client_id, barber_id, service_id, **fields
    )
    return appointment.id, headers


def cancel(client, appointment_id, headers=None):
    return client.post(f"/appointments/{appointment_id}/cancel", headers=headers)


def test_owner_can_cancel(client, db_session):
    appointment_id, headers = setup_appointment(client, db_session)

    response = cancel(client, appointment_id, headers)

    assert response.status_code == 200
    assert response.json()["id"] == appointment_id
    assert response.json()["status"] == "cancelled"
    assert get_appointment_status(db_session, appointment_id) == "cancelled"


def test_another_client_gets_404(client, db_session):
    appointment_id, _ = setup_appointment(client, db_session)
    create_user(client, db_session, "otro@example.com")
    headers = auth_headers(client, "otro@example.com")

    response = cancel(client, appointment_id, headers)

    assert response.status_code == 404
    assert response.json()["detail"] == "appointment not found"
    assert get_appointment_status(db_session, appointment_id) == "confirmed"


def test_appointment_barber_can_cancel(client, db_session):
    appointment_id, _ = setup_appointment(client, db_session)
    headers = auth_headers(client, "pedro@example.com")

    response = cancel(client, appointment_id, headers)

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"
    assert get_appointment_status(db_session, appointment_id) == "cancelled"


def test_another_barber_gets_404(client, db_session):
    appointment_id, _ = setup_appointment(client, db_session)
    admin_headers = auth_headers(client, "admin@example.com")
    other_user_id = create_user(client, db_session, "juan@example.com")
    create_barber(client, admin_headers, other_user_id, "Juan")
    headers = auth_headers(client, "juan@example.com")

    response = cancel(client, appointment_id, headers)

    assert response.status_code == 404
    assert response.json()["detail"] == "appointment not found"
    assert get_appointment_status(db_session, appointment_id) == "confirmed"


def test_admin_can_cancel(client, db_session):
    appointment_id, _ = setup_appointment(client, db_session)
    headers = auth_headers(client, "admin@example.com")

    response = cancel(client, appointment_id, headers)

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"
    assert get_appointment_status(db_session, appointment_id) == "cancelled"


def test_unknown_appointment_returns_404(client, db_session):
    _, headers = setup_appointment(client, db_session)

    response = cancel(client, 9999, headers)

    assert response.status_code == 404
    assert response.json()["detail"] == "appointment not found"


def test_cancel_without_token_returns_401(client, db_session):
    appointment_id, _ = setup_appointment(client, db_session)

    response = cancel(client, appointment_id)

    assert response.status_code == 401
    assert response.json()["detail"] == "invalid or missing token"
    assert get_appointment_status(db_session, appointment_id) == "confirmed"


def test_already_cancelled_returns_409(client, db_session):
    appointment_id, headers = setup_appointment(client, db_session, status="cancelled")

    response = cancel(client, appointment_id, headers)

    assert response.status_code == 409
    assert response.json()["detail"] == "appointment already cancelled"
    assert get_appointment_status(db_session, appointment_id) == "cancelled"


def test_already_started_returns_409(client, db_session):
    appointment_id, headers = setup_appointment(
        client, db_session, starts_at="2020-01-06T10:00:00+00:00"
    )

    response = cancel(client, appointment_id, headers)

    assert response.status_code == 409
    assert response.json()["detail"] == "appointment already started"
    assert get_appointment_status(db_session, appointment_id) == "confirmed"


def test_cancelled_slot_can_be_booked_again(client, db_session):
    _, barber_id, service_id, headers = setup_client_context(client, db_session)
    set_schedule(client, barber_id, [make_day(0, "09:00", "18:00")])
    create_user(client, db_session, "otro@example.com")
    other_headers = auth_headers(client, "otro@example.com")
    body = make_body(barber_id, service_id)
    first = client.post("/appointments", json=body, headers=headers)
    assert first.status_code == 201
    cancelled = cancel(client, first.json()["id"], headers)
    assert cancelled.status_code == 200

    response = client.post("/appointments", json=body, headers=other_headers)

    assert response.status_code == 201
    assert response.json()["status"] == "confirmed"
    assert response.json()["id"] != first.json()["id"]
    assert get_appointment_status(db_session, first.json()["id"]) == "cancelled"
