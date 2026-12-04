from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_db
from app.routers import auth, services, barbers, schedule, appointments, availability

app = FastAPI()
app.include_router(auth.router)
app.include_router(services.router)
app.include_router(barbers.router)
app.include_router(schedule.router)
app.include_router(appointments.router)
app.include_router(availability.router)

@app.get("/health")
def health():
    return {"status": "ok"}

@app.get("/health/ready")
def ready(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="database unavailable")
    return {"status": "ready"}