from datetime import datetime

from app.config import SHOP_TIMEZONE
from app.models import BarberSchedule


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