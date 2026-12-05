from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import delete, select
from app.database import get_db
from app.dependencies import require_roles
from app.models import Barber, BarberSchedule, User
from app.schemas.schedule import ScheduleDayRead, ScheduleUpdate
from app.ids import PathId

router = APIRouter(prefix="/barbers", tags=["schedule"])


@router.put("/{barber_id}/schedule", response_model=list[ScheduleDayRead])
def update_schedule(
    barber_id: PathId,
    data: ScheduleUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("barber")),
) -> list[BarberSchedule]:
    
    barber = db.get(Barber, barber_id)
    if barber is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "barber not found")

    #BOLA
    if current_user.role != "admin" and current_user.id != barber.user_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "not your schedule")

    db.execute(delete(BarberSchedule).where(BarberSchedule.barber_id == barber_id))
    rows = [
        BarberSchedule(barber_id=barber_id, **day.model_dump())
        for day in data.days
    ]
    db.add_all(rows)
    db.commit()
    return rows

@router.get("/{barber_id}/schedule", response_model=list[ScheduleDayRead])
def get_schedule(barber_id: PathId, db: Session = Depends(get_db)) -> list[BarberSchedule]:
    barber = db.get(Barber, barber_id)
    if barber is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "barber not found")

    query = (
        select(BarberSchedule)
        .where(BarberSchedule.barber_id == barber_id)
        .order_by(BarberSchedule.weekday)
    )
    return list(db.scalars(query))