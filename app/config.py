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


