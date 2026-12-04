from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import Barber, Service, User
from app.schemas.appointment import AppointmentCreate, AppointmentRead

router = APIRouter(prefix="/appointments", tags=["appointments"])


@router.post("", response_model=AppointmentRead, status_code=status.HTTP_201_CREATED)
def create_appointment(
    data: AppointmentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # Paso 1: barbero
    barber = db.get(Barber, data.barber_id)
    if barber is None or not barber.active:
        raise HTTPException(status_code=404, detail="barber not found")

    # Paso 2: servicio
    service = db.get(Service, data.service_id)
    if service is None or not service.active:
        raise HTTPException(status_code=404, detail="service not found")

    # Paso 3: no en el pasado
    if data.starts_at <= datetime.now(timezone.utc):
        raise HTTPException(status_code=422, detail="appointment must be in the future")

    # Paso 4: fin de la cita
    ends_at = data.starts_at + timedelta(minutes=service.duration_minutes)

    # Pasos 5 y 6: vienen después