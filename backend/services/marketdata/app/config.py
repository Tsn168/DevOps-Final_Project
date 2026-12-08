from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MARKETDATA_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://marketdata:marketdata@marketdata-db:5432/marketdata"
    binance_api_url: str = "https://api.binance.com/api/v3"
    symbols: str = "BTC/USDT,ETH/USDT"
    poll_interval_seconds: float = Field(default=10, gt=0)
    request_timeout_seconds: float = Field(default=5, gt=0)
    retries: int = Field(default=3, ge=0, le=8)
    retry_backoff_seconds: float = Field(default=0.25, ge=0)
    poll_timeframe: str = "1m"

    @field_validator("symbols")
    @classmethod
    def validate_symbols(cls, value: str) -> str:
        symbols = [symbol.strip().upper() for symbol in value.split(",") if symbol.strip()]
        if not symbols:
            raise ValueError("At least one symbol must be configured")
        return ",".join(symbols)

    @property
    def tracked_symbols(self) -> list[str]:
        return self.symbols.split(",")


@lru_cache
def get_settings() -> Settings:
    return Settings()
