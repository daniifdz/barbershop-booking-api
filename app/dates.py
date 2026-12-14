from datetime import date, datetime, time, timedelta, timezone

# Dates the API accepts, both included.
MIN_DATE = date(2000, 1, 1)
MAX_DATE = date(2100, 12, 31)

# The same range for datetimes, as UTC instants. Comparing aware datetimes does
# not overflow, unlike converting one near year 9999 to another time zone.
MIN_DATETIME = datetime.combine(MIN_DATE, time.min, timezone.utc)
END_DATETIME = datetime.combine(MAX_DATE + timedelta(days=1), time.min, timezone.utc)


def get_now() -> datetime:
    """The current UTC instant. A dependency, so tests can fix the clock."""
    return datetime.now(timezone.utc)

