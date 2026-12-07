"""Settings for the Notification Service (all overridable through env vars)."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="NOTIFICATION_", env_file=".env", extra="ignore")

    service_name: str = "notification"
    database_url: str = "sqlite:///./notification.db"

    portfolio_url: str = "http://localhost:8004"
    http_timeout_seconds: float = 5.0
    http_retries: int = 2

    telegram_bot_token: str = ""
    telegram_api_base: str = "https://api.telegram.org"

    rabbitmq_url: str = ""  # empty disables the consumer
    events_exchange: str = "atb.events"
    events_queue: str = "notification.events"
    start_consumer: bool = True

    daily_summary_enabled: bool = True
    daily_summary_hour_utc: int = 0
    log_level: str = "INFO"
