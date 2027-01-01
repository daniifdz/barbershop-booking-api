import pytest

from tests.helpers import auth_headers, create_barber, create_user

DAY = {"weekday": 0, "start_time": "09:00", "end_time": "14:00"}
EXPECTED_DAY = {"weekday": 0, "start_time": "09:00:00", "end_time": "14:00:00"}

def admin_and_barber(client, db_session):
    create_user(client, db_session, "admin@example.com", role="admin")
    admin_headers = auth_headers(client, "admin@example.com")
    barber_user_id = create_user(client, db_session, "barber@example.com")
    barber_id = create_barber(client, admin_headers, barber_user_id)
    return admin_headers, barber_id


def test_admin_sets_schedule_and_it_can_be_read(client, db_session):
    create_user(client, db_session, "admin@example.com", role="admin")
    admin_headers = auth_headers(client, "admin@example.com")
    barber_user_id = create_user(client, db_session, "barber@example.com")
    barber_id = create_barber(client, admin_headers, barber_user_id)

    response = client.put(
        f"/barbers/{barber_id}/schedule",
        json={"days": [DAY]},
        headers=admin_headers,
    )

    assert response.status_code == 200
    assert response.json() == [EXPECTED_DAY]
    assert client.get(f"/barbers/{barber_id}/schedule").json() == [EXPECTED_DAY]
    
    
def test_barber_can_change_own_schedule(client, db_session):
    create_user(client, db_session, "admin@example.com", role="admin")
    admin_headers = auth_headers(client, "admin@example.com")
    pedro_user_id = create_user(client, db_session, "pedro@example.com")
    pedro_barber_id = create_barber(client, admin_headers, pedro_user_id, "Pedro")
    pedro_headers = auth_headers(client, "pedro@example.com")

    response = client.put(
        f"/barbers/{pedro_barber_id}/schedule",
        json={"days": [DAY]},
        headers=pedro_headers,
    )

    assert response.status_code == 200


def test_barber_cannot_change_another_barbers_schedule(client, db_session):
    create_user(client, db_session, "admin@example.com", role="admin")
    admin_headers = auth_headers(client, "admin@example.com")
    pedro_user_id = create_user(client, db_session, "pedro@example.com")
    laura_user_id = create_user(client, db_session, "laura@example.com")
    create_barber(client, admin_headers, pedro_user_id, "Pedro")
    laura_barber_id = create_barber(client, admin_headers, laura_user_id, "Laura")
    pedro_headers = auth_headers(client, "pedro@example.com")

    response = client.put(
        f"/barbers/{laura_barber_id}/schedule",
        json={"days": [DAY]},
        headers=pedro_headers,
    )

    assert response.status_code == 403
    assert client.get(f"/barbers/{laura_barber_id}/schedule").json() == []
    
    
def test_client_cannot_change_schedule(client, db_session):
    _, barber_id = admin_and_barber(client, db_session)
    create_user(client, db_session, "client@example.com")
    client_headers = auth_headers(client, "client@example.com")

    response = client.put(
        f"/barbers/{barber_id}/schedule", json={"days": [DAY]}, headers=client_headers
    )

    assert response.status_code == 403


def test_change_schedule_without_token_returns_401(client):
    response = client.put("/barbers/1/schedule", json={"days": [DAY]})

    assert response.status_code == 401


def test_change_schedule_of_unknown_barber_returns_404(client, db_session):
    create_user(client, db_session, "admin@example.com", role="admin")
    admin_headers = auth_headers(client, "admin@example.com")

    response = client.put(
        "/barbers/9999/schedule", json={"days": [DAY]}, headers=admin_headers
    )

    assert response.status_code == 404


def test_new_schedule_replaces_the_previous_one(client, db_session):
    admin_headers, barber_id = admin_and_barber(client, db_session)
    url = f"/barbers/{barber_id}/schedule"
    client.put(
        url,
        json={"days": [DAY, {**DAY, "weekday": 1}]},
        headers=admin_headers,
    )
    other_day = {"weekday": 2, "start_time": "10:00", "end_time": "18:00"}
    expected = {"weekday": 2, "start_time": "10:00:00", "end_time": "18:00:00"}

    response = client.put(url, json={"days": [other_day]}, headers=admin_headers)

    assert response.status_code == 200
    assert response.json() == [expected]
    assert client.get(url).json() == [expected]


@pytest.mark.parametrize(
    "payload",
    [
        {"days": [DAY, DAY]},
        {"days": [{**DAY, "start_time": "15:00"}]},
        {"days": [{**DAY, "weekday": 7}]},
        {"days": [{**DAY, "unknown_field": 1}]},
    ],
)
def test_invalid_schedule_returns_422(client, db_session, payload):
    admin_headers, barber_id = admin_and_barber(client, db_session)

    response = client.put(
        f"/barbers/{barber_id}/schedule", json=payload, headers=admin_headers
    )

    assert response.status_code == 422


def test_barber_without_schedule_returns_empty_list(client, db_session):
    _, barber_id = admin_and_barber(client, db_session)

    response = client.get(f"/barbers/{barber_id}/schedule")

    assert response.status_code == 200
    assert response.json() == []


def test_get_schedule_of_unknown_barber_returns_404(client):
    response = client.get("/barbers/9999/schedule")

    assert response.status_code == 404

@pytest.mark.parametrize(
    "start, end",
    [("10:00", "12:00+02:00"), ("10:00Z", "12:00"), ("10:00+02:00", "12:00+02:00")],
)
def test_schedule_rejects_timezone_offsets(client, db_session, start, end):
    headers, barber_id = admin_and_barber(client, db_session)
    url = f"/barbers/{barber_id}/schedule"
    day = {**DAY, "start_time": start, "end_time": end}

    response = client.put(url, json={"days": [day]}, headers=headers)

    assert response.status_code == 422
    assert client.get(url).json() == []
