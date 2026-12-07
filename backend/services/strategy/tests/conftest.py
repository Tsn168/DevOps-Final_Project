"""Test fixtures: in-memory-style SQLite DB, fake dependencies, helper candle builders."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.clients import UpstreamError
from app.config import Settings
from app.domain.engine import Candle
from app.factory import create_app


def candles_from(closes: list[int | float], start: datetime | None = None) -> list[Candle]:
    """OHLCV bars where open=high=low=close, one per minute."""
    start = start or datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    out: list[Candle] = []
    for i, close in enumerate(closes):
        price = Decimal(str(close))
        out.append(
            Candle(
                timestamp=(start + timedelta(minutes=i)).isoformat(),
                open=price,
                high=price,
                low=price,
                close=price,
                volume=Decimal(1),
            )
        )
    return out


# fast SMA(9) crosses above slow SMA(21) on the final bar.
BUY_CANDLES = candles_from([100] * 25 + [110])
SELL_CANDLES = candles_from([100] * 25 + [90])
HOLD_CANDLES = candles_from([100] * 26)


class FakeMarket:
    def __init__(self, candles: list[Candle] | None = None, error: Exception | None = None) -> None:
        self.candles = candles if candles is not None else BUY_CANDLES
        self.error = error
        self.calls: list[dict[str, Any]] = []

    async def get_candles(self, symbol: str, *, interval: str, limit: int, request_id=None):
        self.calls.append({"symbol": symbol, "interval": interval, "limit": limit, "request_id": request_id})
        if self.error is not None:
            raise self.error
        return self.candles


class FakeTrading:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.orders: list[dict[str, Any]] = []

    async def place_order(self, order: dict[str, Any], *, request_id=None):
        self.orders.append(order)
        if self.error is not None:
            raise self.error
        return {"id": "ord-1", "status": "FILLED"}


@dataclass
class FakePublisher:
    published: list[tuple[str, bytes, str]] = field(default_factory=list)
    started: bool = False
    closed: bool = False

    async def start(self) -> None:
        self.started = True

    async def close(self) -> None:
        self.closed = True

    async def publish(self, routing_key: str, body: bytes, message_id: str) -> bool:
        self.published.append((routing_key, body, message_id))
        return True


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(
        database_url=f"sqlite:///{tmp_path / 'strategy.db'}",
        start_scheduler=False,
        evaluation_interval_seconds=0,
        rabbitmq_url="",
    )


@contextmanager
def make_client(
    settings: Settings,
    *,
    candles: list[Candle] | None = None,
    market_error: Exception | None = None,
    trading_error: Exception | None = None,
) -> Iterator[tuple[TestClient, FakeMarket, FakeTrading, FakePublisher]]:
    market = FakeMarket(candles, market_error)
    trading = FakeTrading(trading_error)
    publisher = FakePublisher()
    app = create_app(settings, market_client=market, order_placer=trading, publisher=publisher)
    with TestClient(app) as client:
        yield client, market, trading, publisher


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with make_client(settings) as (test_client, _, _, _):
        yield test_client


__all__ = [
    "BUY_CANDLES",
    "SELL_CANDLES",
    "HOLD_CANDLES",
    "FakeMarket",
    "FakeTrading",
    "FakePublisher",
    "UpstreamError",
    "candles_from",
    "make_client",
]
