"""Test fixtures: isolated SQLite DB, a fake Market Data Service and the app under test."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.db import Base, make_engine, make_session_factory
from app.factory import create_app
from app.market import MarketDataUnavailable


@dataclass
class FakeMarket:
    """Stands in for MarketDataClient; records the symbols it was asked to price."""

    prices: dict[str, Decimal] = field(default_factory=dict)
    error: Exception | None = None
    calls: list[tuple[str, str | None]] = field(default_factory=list)

    async def get_price(self, symbol: str, request_id: str | None = None) -> Decimal:
        self.calls.append((symbol, request_id))
        if self.error is not None:
            raise self.error
        if symbol not in self.prices:
            raise MarketDataUnavailable(f"no price for {symbol}")
        return self.prices[symbol]


def failing_market() -> FakeMarket:
    return FakeMarket(error=MarketDataUnavailable("GET /prices/BTCUSDT failed: connection refused"))


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(
        database_url=f"sqlite:///{tmp_path / 'portfolio.db'}",
        starting_balance=Decimal("10000"),
    )


@pytest.fixture
def memory_engine() -> Iterator[Engine]:
    engine = make_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def session(memory_engine: Engine) -> Iterator[Session]:
    factory: sessionmaker[Session] = make_session_factory(memory_engine)
    with factory() as test_session:
        yield test_session


@contextmanager
def make_client(
    settings: Settings,
    *,
    market: FakeMarket | None = None,
) -> Iterator[tuple[TestClient, FakeMarket]]:
    fake_market = market if market is not None else FakeMarket(prices={"BTC/USDT": Decimal("98000")})
    app = create_app(settings, market_client=fake_market)  # type: ignore[arg-type]
    with TestClient(app) as client:
        yield client, fake_market


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with make_client(settings) as (test_client, _):
        yield test_client


def buy(order_id: str = "ord-1", **overrides: Any) -> dict[str, str]:
    body = {
        "order_id": order_id,
        "symbol": "BTC/USDT",
        "side": "BUY",
        "quantity": "0.01000000",
        "price": "97250.00000000",
        "fee": "0.97250000",
    }
    body.update(overrides)
    return body


def sell(order_id: str = "ord-2", **overrides: Any) -> dict[str, str]:
    return buy(order_id=order_id, side="SELL", **overrides)


__all__ = ["FakeMarket", "buy", "failing_market", "make_client", "sell"]
