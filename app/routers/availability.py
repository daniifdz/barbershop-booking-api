from datetime import date, datetime, time

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.booking import available_slots, booking_horizon
from app.config import SHOP_TIMEZONE
from app.database import get_db
from app.dates import MAX_DATE, MIN_DATE, get_now
from app.models import Appointment, Barber, BarberSchedule, Service
from app.schemas.availability import AvailabilityRead

from app.ids import PathId, QueryId


router = APIRouter(prefix="/barbers", tags=["availability"])


@router.get("/{barber_id}/availability", response_model=AvailabilityRead)
def get_availability(
    barber_id: PathId,
    service_id: QueryId,
    day: date = Query(alias="date", ge=MIN_DATE, le=MAX_DATE),
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
):
    barber = db.get(Barber, barber_id)
    if barber is None or not barber.active:
        raise HTTPException(status_code=404, detail="barber not found")

    service = db.get(Service, service_id)
    if service is None or not service.active:
        raise HTTPException(status_code=404, detail="service not found")

    latest = booking_horizon(now)
    day_start = datetime.combine(day, time.min, SHOP_TIMEZONE)
    if day_start > latest:
        raise HTTPException(status_code=422, detail="date is too far in the future")

    schedule = db.scalar(
        select(BarberSchedule).where(
            BarberSchedule.barber_id == barber.id,
            BarberSchedule.weekday == day.weekday(),
        )
    )

    day_end = datetime.combine(day, time.max, SHOP_TIMEZONE)
    appointments = db.scalars(
        select(Appointment).where(
            Appointment.barber_id == barber.id,
            Appointment.status == "confirmed",
            Appointment.starts_at < day_end,
            Appointment.ends_at > day_start,
        )
    )
    busy = [(item.starts_at, item.ends_at) for item in appointments]

    slots = available_slots(
        schedule, busy, service.duration_minutes, day, now, latest
    )
    return AvailabilityRead(date=day, service_id=service.id, slots=slots)
