"""Settings for the Strategy Service (all overridable through env vars)."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="STRATEGY_", env_file=".env", extra="ignore")

    service_name: str = "strategy"
    # Postgres in Docker (set STRATEGY_DATABASE_URL); SQLite keeps local runs zero-setup.
    database_url: str = "sqlite:///./strategy.db"

    # Direct service URLs, not the gateway (service-to-service calls).
    market_data_url: str = "http://localhost:8001"
    trading_url: str = "http://localhost:8003"
    http_timeout_seconds: float = 5.0
    http_retries: int = 2

    # Evaluation schedule.
    evaluation_interval_seconds: float = 30
    candle_interval: str = "1m"
    request_timeout_seconds: float = 5.0

    rabbitmq_url: str = ""  # e.g. amqp://guest:guest@rabbitmq:5672/ ; empty disables publishing
    events_exchange: str = "atb.events"
    start_scheduler: bool = True
    log_level: str = "INFO"
