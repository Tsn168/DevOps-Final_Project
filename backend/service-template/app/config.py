from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SERVICE_", env_file=".env", extra="ignore")

    service_name: str = "service-template"
    database_url: str = "sqlite:///./service.db"
    log_level: str = "INFO"
    http_timeout_seconds: float = Field(default=5, gt=0)
    http_retries: int = Field(default=2, ge=0, le=8)


@lru_cache
def get_settings() -> Settings:
    return Settings()
