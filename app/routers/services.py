from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_roles
from app.models import Service
from app.schemas.service import ServiceCreate, ServiceRead
from sqlalchemy import select



router = APIRouter(prefix="/services", tags=["services"])

@router.post(
    "",
    response_model=ServiceRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_roles("admin"))],
)
def create_service(data: ServiceCreate, db: Session = Depends(get_db)) -> Service:
    service = Service(**data.model_dump())
    db.add(service)
    db.commit()
    db.refresh(service)
    return service


@router.get("", response_model=list[ServiceRead])
def list_services(db: Session = Depends(get_db)) -> list[Service]:
    query = select(Service).where(Service.active).order_by(Service.name)
    return list(db.scalars(query))