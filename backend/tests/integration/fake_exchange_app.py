"""Market Data Service with a fake exchange, used by the integration tests.

Runs the real Market Data app (real routes, real database, real OHLCV parsing)
and replaces only ccxt. The price series makes SMA(9) cross above SMA(21) on
the newest candle, so ``POST /strategies/{id}/run`` produces a BUY
deterministically instead of depending on the live market.

    PYTHONPATH=tests/integration:services/marketdata python -m fake_exchange_app
"""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import uvicorn
from app.main import create_app

# 25 flat candles then one jump: fast SMA ends above the slow SMA.
CLOSES = [Decimal(100)] * 25 + [Decimal(110)]
START = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)


class FakeExchange:
    """The three methods the Market Data Service calls on ccxt."""

    async def fetch_ticker(self, symbol: str) -> dict[str, Any]:
        return {"symbol": symbol, "last": str(CLOSES[-1])}

    async def fetch_ohlcv(self, symbol: str, timeframe: str = "1m", limit: int = 100) -> list[list[Any]]:
        rows = []
        for index, close in enumerate(CLOSES):
            timestamp = int((START + timedelta(minutes=index)).timestamp() * 1000)
            text = str(close)
            rows.append([timestamp, text, text, text, text, "1"])
        return rows[-limit:]

    async def close(self) -> None:
        return None


def main() -> None:
    app = create_app(exchange=FakeExchange(), start_poller=True)
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ["PORT"]), log_level="warning")


if __name__ == "__main__":
    main()
