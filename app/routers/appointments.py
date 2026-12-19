from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.booking import booking_horizon, can_manage_appointment, fits_in_schedule
from app.config import SHOP_TIMEZONE
from app.database import get_db
from app.dates import get_now
from app.dependencies import get_current_user, lock_active_user
from app.models import Appointment, Barber, BarberSchedule, Service, User
from app.schemas.appointment import AppointmentCreate, AppointmentRead

from app.ids import PathId


router = APIRouter(prefix="/appointments", tags=["appointments"])


@router.post("", response_model=AppointmentRead, status_code=status.HTTP_201_CREATED)
def create_appointment(
    data: AppointmentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    now: datetime = Depends(get_now),
):
    # Paso 0: el usuario sigue activo; el bloqueo espera a una baja en curso
    lock_active_user(db, current_user.id)

    # Paso 1: barbero
    barber = db.get(Barber, data.barber_id)
    if barber is None or not barber.active:
        raise HTTPException(status_code=404, detail="barber not found")

    # Paso 2: servicio
    service = db.get(Service, data.service_id)
    if service is None or not service.active:
        raise HTTPException(status_code=404, detail="service not found")

    # Paso 3: no en el pasado
    if data.starts_at <= now:
        raise HTTPException(status_code=422, detail="appointment must be in the future")
    if data.starts_at > booking_horizon(now):
        raise HTTPException(status_code=422, detail="appointment is too far in the future")

    # Paso 4: fin de la cita
    ends_at = data.starts_at + timedelta(minutes=service.duration_minutes)

    # Paso 5: dentro del horario del barbero (el día se calcula en hora local)
    weekday = data.starts_at.astimezone(SHOP_TIMEZONE).weekday()
    schedule = db.scalar(
        select(BarberSchedule).where(
            BarberSchedule.barber_id == barber.id,
            BarberSchedule.weekday == weekday,
        )
    )
    if not fits_in_schedule(data.starts_at, ends_at, schedule):
        raise HTTPException(status_code=422, detail="outside barber schedule")

    # Paso 6: guardar; la exclusion constraint de la base de datos impide los solapes
    appointment = Appointment(
        user_id=current_user.id,
        barber_id=barber.id,
        service_id=service.id,
        starts_at=data.starts_at,
        ends_at=ends_at,
        status="confirmed",
    )
    db.add(appointment)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if error.orig.diag.constraint_name != "appointments_no_overlap":
            raise
        raise HTTPException(status_code=409, detail="slot already taken")

    return appointment


@router.get("/me", response_model=list[AppointmentRead])
def list_my_appointments(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[Appointment]:
    query = (
        select(Appointment)
        .where(Appointment.user_id == current_user.id)
        .order_by(Appointment.starts_at)
    )
    return list(db.scalars(query))


@router.post("/{appointment_id}/cancel", response_model=AppointmentRead)
def cancel_appointment(
    appointment_id: PathId,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Appointment:
    not_found = HTTPException(status_code=404, detail="appointment not found")
    appointment = db.get(Appointment, appointment_id)
    if appointment is None:
        raise not_found

    barber = db.get(Barber, appointment.barber_id)
    if not can_manage_appointment(
        current_user.role, current_user.id, appointment.user_id, barber.user_id
    ):
        raise not_found

    if appointment.status == "cancelled":
        raise HTTPException(status_code=409, detail="appointment already cancelled")
    if appointment.starts_at <= datetime.now(timezone.utc):
        raise HTTPException(status_code=409, detail="appointment already started")

    appointment.status = "cancelled"
    db.commit()
    return appointment