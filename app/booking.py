from datetime import date, datetime, timedelta, timezone

from app.config import SHOP_TIMEZONE
from app.models import BarberSchedule

SLOT_STEP_MINUTES = 30


def fits_in_schedule(
    starts_at: datetime, ends_at: datetime, schedule: BarberSchedule | None
) -> bool:
    if schedule is None:
        return False

    local_start = starts_at.astimezone(SHOP_TIMEZONE)
    local_end = ends_at.astimezone(SHOP_TIMEZONE)

    if local_start.date() != local_end.date():
        return False

    return (
        schedule.start_time <= local_start.time()
        and local_end.time() <= schedule.end_time
    )


def available_slots(
    schedule: BarberSchedule | None,
    busy: list[tuple[datetime, datetime]],
    duration_minutes: int,
    day: date,
    now: datetime,
) -> list[datetime]:
    if schedule is None:
        return []

    opening = datetime.combine(day, schedule.start_time, SHOP_TIMEZONE)
    closing = datetime.combine(day, schedule.end_time, SHOP_TIMEZONE)
    duration = timedelta(minutes=duration_minutes)
    # se avanza en UTC para que los cambios de hora no dupliquen ni inventen huecos
    starts_at = opening.astimezone(timezone.utc)
    slots = []

    while starts_at < closing:
        ends_at = starts_at + duration
        overlaps = any(
            starts_at < busy_end and busy_start < ends_at
            for busy_start, busy_end in busy
        )
        is_free = starts_at > now and not overlaps
        if is_free and fits_in_schedule(starts_at, ends_at, schedule):
            slots.append(starts_at)
        starts_at += timedelta(minutes=SLOT_STEP_MINUTES)

    return slots


def can_manage_appointment(
    role: str, user_id: int, appointment_user_id: int, barber_user_id: int
) -> bool:
    return role == "admin" or user_id in (appointment_user_id, barber_user_id)