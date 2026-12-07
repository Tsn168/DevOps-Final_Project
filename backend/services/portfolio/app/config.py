"""Settings for the Portfolio Service (all overridable through env vars)."""

from decimal import Decimal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PORTFOLIO_", env_file=".env", extra="ignore")

    service_name: str = "portfolio"
    # Postgres in Docker (set PORTFOLIO_DATABASE_URL); SQLite keeps local runs zero-setup.
    database_url: str = "sqlite:///./portfolio.db"

    # Direct service URL, not the gateway (service-to-service calls).
    market_data_url: str = "http://localhost:8001"
    http_timeout_s: float = 5.0
    http_retries: int = 2

    starting_balance: Decimal = Decimal("10000")

    # False (default): /positions and /performance fall back to the average
    # entry price when Market Data is down. True: they answer 503 instead.
    market_data_strict: bool = False

    log_level: str = "INFO"
