"""Settings for the Trading Service (all overridable through TRADING_* env vars)."""

from decimal import Decimal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TRADING_", env_file=".env", extra="ignore")

    service_name: str = "trading"
    # Postgres in Docker (set TRADING_DATABASE_URL); SQLite keeps local runs zero-setup.
    database_url: str = "sqlite:///./trading.db"

    # Direct service URLs, not the gateway (service-to-service calls). Host names
    # match the gateway's upstreams (infra/gateway/gateway.conf: http://<name>:8000).
    market_data_url: str = "http://market:8000"
    portfolio_url: str = "http://portfolio:8000"
    http_timeout_s: float = 3.0
    http_retries: int = 3  # attempts per downstream call, including the first

    fee_pct: Decimal = Decimal("0.1")
    slippage_pct: Decimal = Decimal("0.05")

    rabbitmq_url: str = ""  # e.g. amqp://guest:guest@rabbitmq:5672/ ; empty = events are only logged
    events_exchange: str = "atb.events"
    log_level: str = "INFO"
