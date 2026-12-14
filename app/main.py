from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import logging

from fastapi import Depends, FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import (
    CORS_EXPOSED_HEADERS,
    get_client_ip_header,
    get_cors_origins,
    get_max_request_body_bytes,
    get_settings,
)
from app.logging_config import setup_logging
from app.middleware import (
    BodyLimitMiddleware,
    SecurityHeadersMiddleware,
    request_id_middleware,
)


from app.database import get_db
from app.routers import auth, services, barbers, schedule, appointments, availability

from app.errors import unhandled_exception_handler, validation_exception_handler

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    get_settings()  # Fail at startup, not on the first request, if misconfigured.
    header = get_client_ip_header()
    logging.getLogger("app.rate_limit").info(
        "rate limiting reads the client IP from the %s",
        f"header {header}" if header else "connection address",
    )
    yield


app = FastAPI(lifespan=lifespan)

setup_logging()
# Added first so it is the innermost middleware: its 413 still gets the request
# id, the access log line and the CORS headers.
app.add_middleware(BodyLimitMiddleware, max_bytes=get_max_request_body_bytes())
app.middleware("http")(request_id_middleware)
app.add_exception_handler(Exception, unhandled_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
# Outside the middlewares above, so it also covers their error responses.
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_origins(),
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
    allow_credentials=False,
    expose_headers=CORS_EXPOSED_HEADERS,
)
# Added last so it is the outermost middleware: it also covers the preflight
# requests that CORSMiddleware answers by itself.
app.add_middleware(SecurityHeadersMiddleware)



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