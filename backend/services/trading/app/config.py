"""Settings read from environment variables. Defaults match the Docker Compose network."""

import os
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Settings:
    market_data_url: str = "http://market-data:8000"
    portfolio_url: str = "http://portfolio:8000"
    http_timeout_s: float = 3.0
    http_retries: int = 3  # attempts per downstream call, including the first
    fee_pct: Decimal = Decimal("0.1")
    slippage_pct: Decimal = Decimal("0.05")

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            market_data_url=os.getenv("MARKET_DATA_URL", cls.market_data_url),
            portfolio_url=os.getenv("PORTFOLIO_URL", cls.portfolio_url),
            http_timeout_s=float(os.getenv("HTTP_TIMEOUT_S", cls.http_timeout_s)),
            http_retries=int(os.getenv("HTTP_RETRIES", cls.http_retries)),
            fee_pct=Decimal(os.getenv("PAPER_FEE_PCT", cls.fee_pct)),
            slippage_pct=Decimal(os.getenv("PAPER_SLIPPAGE_PCT", cls.slippage_pct)),
        )
