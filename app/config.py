import os

from pydantic_settings import BaseSettings

from zoneinfo import ZoneInfo

SHOP_TIMEZONE = ZoneInfo("Europe/Madrid")
class Settings(BaseSettings):
    database_url: str
    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30


def get_settings() -> Settings:
    return Settings()


DEFAULT_CORS_ORIGINS = ["http://localhost:5173", "http://localhost:4173"]


def get_cors_origins() -> list[str]:
    """Allowed CORS origins from CORS_ORIGINS (comma-separated); never "*"."""
    raw = os.environ.get("CORS_ORIGINS", "")
    origins = [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]
    if "*" in origins:
        raise ValueError('CORS_ORIGINS must list explicit origins, "*" is not allowed')
    return origins or list(DEFAULT_CORS_ORIGINS)
