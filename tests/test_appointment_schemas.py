import pytest
from pydantic import ValidationError

from app.schemas.appointment import AppointmentCreate

VALID = {
    "barber_id": 1,
    "service_id": 1,
    "starts_at": "2030-01-07T10:00:00+00:00",
}


def test_valid_body_is_accepted():
    data = AppointmentCreate(**VALID)
    assert data.barber_id == 1


@pytest.mark.parametrize("extra", [{"ends_at": "2030-01-07T18:00:00+00:00"}, {"status": "cancelled"}, {"user_id": 5}])
def test_extra_fields_are_rejected(extra):
    with pytest.raises(ValidationError):
        AppointmentCreate(**VALID, **extra)


@pytest.mark.parametrize("field", ["barber_id", "service_id"])
@pytest.mark.parametrize("value", [0, -1])
def test_ids_must_be_positive(field, value):
    with pytest.raises(ValidationError):
        AppointmentCreate(**{**VALID, field: value})


def test_starts_at_without_timezone_is_rejected():
    with pytest.raises(ValidationError):
        AppointmentCreate(**{**VALID, "starts_at": "2030-01-07T10:00:00"})