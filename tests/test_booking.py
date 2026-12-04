from datetime import date, datetime, time, timezone

import pytest

from app.booking import available_slots, can_manage_appointment, fits_in_schedule
from app.config import SHOP_TIMEZONE
from app.models import BarberSchedule


def make_schedule(start=time(9, 0), end=time(14, 0)):
    return BarberSchedule(barber_id=1, weekday=0, start_time=start, end_time=end)


def madrid(hour, minute, day=7):
    return datetime(2030, 1, day, hour, minute, tzinfo=SHOP_TIMEZONE)


@pytest.mark.parametrize(
    "start, end, expected",
    [
        ((13, 15), (13, 45), True),
        ((13, 30), (14, 0), True),
        ((13, 45), (14, 15), False),
        ((8, 45), (9, 15), False),
        ((9, 0), (9, 30), True),
    ],
)
def test_fits_in_schedule_cases(start, end, expected):
    schedule = make_schedule()
    result = fits_in_schedule(madrid(*start), madrid(*end), schedule)
    assert result is expected


def test_no_schedule_means_does_not_fit():
    assert fits_in_schedule(madrid(10, 0), madrid(10, 30), None) is False


def test_times_are_compared_in_shop_timezone():
    # 13:30-14:00 UTC son las 14:30-15:00 en Madrid (enero = UTC+1)
    starts = datetime(2030, 1, 7, 13, 30, tzinfo=timezone.utc)
    ends = datetime(2030, 1, 7, 14, 0, tzinfo=timezone.utc)
    assert fits_in_schedule(starts, ends, make_schedule()) is False


def test_appointment_crossing_midnight_does_not_fit():
    schedule = make_schedule(start=time(9, 0), end=time(23, 59))
    starts = madrid(23, 45)
    ends = madrid(0, 15, day=8)
    assert fits_in_schedule(starts, ends, schedule) is False


MONDAY = date(2030, 1, 7)
BEFORE_MONDAY = datetime(2030, 1, 1, tzinfo=timezone.utc)


def test_no_schedule_means_no_slots():
    slots = available_slots(None, [], 30, MONDAY, BEFORE_MONDAY)

    assert slots == []


def test_free_day_offers_every_slot_in_utc():
    schedule = make_schedule(end=time(11, 0))

    slots = available_slots(schedule, [], 30, MONDAY, BEFORE_MONDAY)

    assert slots == [madrid(9, 0), madrid(9, 30), madrid(10, 0), madrid(10, 30)]
    assert all(slot.tzinfo == timezone.utc for slot in slots)


def test_appointment_removes_overlapping_slot():
    schedule = make_schedule(end=time(11, 0))
    busy = [(madrid(9, 30), madrid(10, 0))]

    slots = available_slots(schedule, busy, 30, MONDAY, BEFORE_MONDAY)

    assert slots == [madrid(9, 0), madrid(10, 0), madrid(10, 30)]


def test_consecutive_appointment_does_not_block():
    schedule = make_schedule(start=time(10, 0), end=time(11, 30))
    busy = [(madrid(10, 0), madrid(10, 30)), (madrid(11, 0), madrid(11, 30))]

    slots = available_slots(schedule, busy, 30, MONDAY, BEFORE_MONDAY)

    assert slots == [madrid(10, 30)]


def test_slot_that_does_not_fit_before_closing_is_not_offered():
    schedule = make_schedule(end=time(11, 0))

    slots = available_slots(schedule, [], 45, MONDAY, BEFORE_MONDAY)

    assert slots == [madrid(9, 0), madrid(9, 30), madrid(10, 0)]


def test_past_slots_are_omitted():
    schedule = make_schedule(end=time(11, 0))

    slots = available_slots(schedule, [], 30, MONDAY, now=madrid(9, 30))

    assert slots == [madrid(10, 0), madrid(10, 30)]


CLIENT_ID = 1
BARBER_USER_ID = 2
OTHER_ID = 3


@pytest.mark.parametrize(
    "role, user_id, expected",
    [
        ("client", CLIENT_ID, True),
        ("client", OTHER_ID, False),
        ("barber", BARBER_USER_ID, True),
        ("barber", OTHER_ID, False),
        ("admin", OTHER_ID, True),
    ],
    ids=["owner", "other-client", "own-barber", "other-barber", "admin"],
)
def test_can_manage_appointment(role, user_id, expected):
    result = can_manage_appointment(role, user_id, CLIENT_ID, BARBER_USER_ID)

    assert result is expected