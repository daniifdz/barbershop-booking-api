from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_roles
from app.models import Barber, User
from app.schemas.barber import BarberCreate, BarberRead

router = APIRouter(prefix="/barbers", tags=["barbers"])


@router.post(
    "",
    response_model=BarberRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_roles("admin"))],
)
def create_barber(data: BarberCreate, db: Session = Depends(get_db))-> Barber:
    user = db.get(User, data.user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "user not found")
    # Before anything else, so an inactive user's role is never changed.
    if not user.active:
        raise HTTPException(status.HTTP_409_CONFLICT, "user is inactive")
    
    existing = db.scalar(select(Barber).where(Barber.user_id == data.user_id))
    
    if existing is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "user is already a barber")

    if user.role == "client":
        user.role = "barber"

    barber = Barber(user_id=data.user_id, display_name=data.display_name)
    db.add(barber)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "user is already a barber")
    db.refresh(barber)
    return barber

@router.get("", response_model=list[BarberRead])
def list_barbers(db: Session = Depends(get_db)) -> list[Barber]:
    query = select(Barber).where(Barber.active.is_(True)).order_by(Barber.id)
    return list(db.scalars(query))