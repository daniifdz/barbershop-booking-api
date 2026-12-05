import pytest

from app.ids import MAX_ID
from tests.helpers import auth_headers, create_user, make_day



BAD_IDS = [
    (0, "greater_than"),
    (MAX_ID + 1, "less_than_equal"),
]


@pytest.mark.parametrize(
    "bad_id, expected_type", BAD_IDS
)
@pytest.mark.parametrize(
    "url, field",
    [
        ("/barbers/{bad_id}/availability?service_id=1&date=2026-12-10", "barber_id"),
        ("/barbers/1/availability?service_id={bad_id}&date=2026-12-10", "service_id"),
        ("/barbers/{bad_id}/schedule", "barber_id"),
    ],
)
def test_out_of_range_id_returns_422(client, url, field, bad_id, expected_type):
    # Actuar
    response = client.get(url.format(bad_id=bad_id))

    # Comprobar
    assert response.status_code == 422
    error = response.json()["detail"][0]
    assert error["loc"][-1] == field
    assert error["type"] == expected_type


@pytest.mark.parametrize(
    "bad_id, expected_type",BAD_IDS

)
def test_cancel_out_of_range_id_returns_422(client, db_session, bad_id, expected_type):
    # Preparar
    create_user(client, db_session, "example@test.com", "client")
    headers = auth_headers(client, "example@test.com")

    # Actuar
    response = client.post(f"/appointments/{bad_id}/cancel", headers=headers)

    # Comprobar
    assert response.status_code == 422
    error = response.json()["detail"][0]
    assert error["loc"][-1] == "appointment_id"
    assert error["type"] == expected_type
    
    
    
@pytest.mark.parametrize(
    "bad_id, expected_type",BAD_IDS
)
@pytest.mark.parametrize(
    "url, role, base_body, field",
    [
        ("/barbers", "admin", {"user_id": 1, "display_name": "Test"}, "user_id"),
        (
            "/appointments",
            "client",
            {"barber_id": 1, "service_id": 1, "starts_at": "2030-01-01T10:00:00+01:00"},
            "barber_id",
        ),
        (
            "/appointments",
            "client",
            {"barber_id": 1, "service_id": 1, "starts_at": "2030-01-01T10:00:00+01:00"},
            "service_id",
        ),
    ],
)
def test_body_out_of_range_id_returns_422(
    client, db_session, url, role, base_body, field, bad_id, expected_type
):
    # Preparar
    create_user(client, db_session, "example@test.com", role)
    headers = auth_headers(client, "example@test.com")
    body = {**base_body, field: bad_id}

    # Actuar
    response = client.post(url, json=body, headers=headers)

    # Comprobar
    assert response.status_code == 422
    error = response.json()["detail"][0]
    assert error["loc"][-1] == field
    assert error["type"] == expected_type
    
   
    
@pytest.mark.parametrize("bad_id, expected_type", BAD_IDS)
def test_update_schedule_out_of_range_id_returns_422(
    client, db_session, bad_id, expected_type
):
    # Preparar
    create_user(client, db_session, "example@test.com", "admin")
    headers = auth_headers(client, "example@test.com")
    body = {"days": [make_day(0, "09:00", "18:00")]}

    # Actuar
    response = client.put(f"/barbers/{bad_id}/schedule", json=body, headers=headers)

    # Comprobar
    assert response.status_code == 422
    error = response.json()["detail"][0]
    assert error["loc"][-1] == "barber_id"
    assert error["type"] == expected_type
    
    
@pytest.mark.parametrize(
    "url",
    [
        f"/barbers/{MAX_ID}/schedule",
        f"/barbers/{MAX_ID}/availability?service_id=1&date=2026-12-10",
    ],
)
def test_max_id_is_valid_and_not_found(client, url):
    # Actuar
    response = client.get(url)

    # Comprobar
    assert response.status_code == 404
    assert response.json()["detail"] == "barber not found"