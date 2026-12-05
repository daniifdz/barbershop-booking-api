import pytest

from app.ids import MAX_ID


@pytest.mark.parametrize(
    "bad_id, expected_type",
    [
        (0, "greater_than"),
        (MAX_ID + 1, "less_than_equal"),
    ],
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