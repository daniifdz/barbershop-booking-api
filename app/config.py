import os
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from zoneinfo import ZoneInfo

SHOP_TIMEZONE = ZoneInfo("Europe/Madrid")
MIN_JWT_SECRET_LENGTH = 32
# Placeholder shipped in .env.example.
TEMPLATE_JWT_SECRET = "change-me"
DEFAULT_MAX_REQUEST_BODY_BYTES = 16 * 1024
DEFAULT_BOOKING_HORIZON_DAYS = 90
MAX_BOOKING_HORIZON_DAYS = 365


class DatabaseSettings(BaseSettings):
    # Validation errors must never echo secrets into the logs.
    model_config = SettingsConfigDict(hide_input_in_errors=True)

    database_url: str


class Settings(DatabaseSettings):
    jwt_secret_key: str
    jwt_algorithm: Literal["HS256"] = "HS256"
    access_token_expire_minutes: int = 30
    # How many days ahead appointments can be booked, from now.
    booking_horizon_days: int = Field(
        default=DEFAULT_BOOKING_HORIZON_DAYS, ge=1, le=MAX_BOOKING_HORIZON_DAYS
    )

    @field_validator("jwt_secret_key")
    @classmethod
    def check_jwt_secret_strength(cls, value: str) -> str:
        if value == TEMPLATE_JWT_SECRET or len(value) < MIN_JWT_SECRET_LENGTH:
            raise ValueError(
                f"JWT_SECRET_KEY must have at least {MIN_JWT_SECRET_LENGTH} "
                "characters and must not be the template value"
            )
        return value


def get_settings() -> Settings:
    return Settings()


def get_database_url() -> str:
    """On its own, so that connecting does not require the API's JWT_SECRET_KEY."""
    return DatabaseSettings().database_url


def get_client_ip_header() -> str:
    """Header with the client IP, from CLIENT_IP_HEADER; empty if none."""
    return os.environ.get("CLIENT_IP_HEADER", "").strip()


def get_max_request_body_bytes() -> int:
    """Largest accepted request body, from MAX_REQUEST_BODY_BYTES."""
    raw = os.environ.get("MAX_REQUEST_BODY_BYTES", "").strip()
    if not raw:
        return DEFAULT_MAX_REQUEST_BODY_BYTES
    if not raw.isdecimal() or int(raw) == 0:
        raise ValueError("MAX_REQUEST_BODY_BYTES must be a positive integer")
    return int(raw)


DEFAULT_CORS_ORIGINS = ["http://localhost:5173", "http://localhost:4173"]
# Response headers the browser lets the web app read.
CORS_EXPOSED_HEADERS = ["X-Request-ID", "Retry-After"]


def get_cors_origins() -> list[str]:
    """Allowed CORS origins from CORS_ORIGINS (comma-separated); never "*"."""
    raw = os.environ.get("CORS_ORIGINS", "")
    origins = [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]
    if "*" in origins:
        raise ValueError('CORS_ORIGINS must list explicit origins, "*" is not allowed')
    return origins or list(DEFAULT_CORS_ORIGINS)
