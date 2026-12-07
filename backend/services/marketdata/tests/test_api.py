import asyncio
from datetime import UTC, datetime
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import Settings
from app.main import create_app
from app.models import Base, MarketPrice


class FakeExchange:
    def __init__(self):
        self.candle_fetches = 0

    async def fetch_ohlcv(self, symbol, interval, limit):
        self.candle_fetches += 1
        return [[1_765_000_000_000, "10", "12", "9", "11", "2"]]

    async def close(self):
        return None


def test_market_data_api_returns_symbols_and_persists_fetched_candles(tmp_path):
    exchange = FakeExchange()
    app = create_app(
        settings=Settings(
            database_url=f"sqlite+aiosqlite:///{tmp_path}/api.db",
            symbols="BTC/USDT",
        ),
        exchange=exchange,
        start_poller=False,
    )
    with TestClient(app) as client:
        assert client.get("/symbols").json() == ["BTC/USDT"]

        response = client.get("/candles/BTC%2FUSDT?interval=1m&limit=10")
        assert response.status_code == 200
        assert response.json() == [
            {
                "timestamp": "2025-12-06T05:46:40Z",
                "open": "10.000000000000",
                "high": "12.000000000000",
                "low": "9.000000000000",
                "close": "11.000000000000",
                "volume": "2.000000000000",
            }
        ]
        assert client.get("/candles/BTC%2FUSDT?interval=1m&limit=10").status_code == 200
        assert exchange.candle_fetches == 1

        unavailable = client.get("/prices/BTC%2FUSDT")
        assert unavailable.status_code == 503


def test_api_rejects_unconfigured_symbol_and_invalid_interval(tmp_path):
    app = create_app(
        settings=Settings(
            database_url=f"sqlite+aiosqlite:///{tmp_path}/bad.db",
            symbols="BTC/USDT",
        ),
        exchange=FakeExchange(),
        start_poller=False,
    )
    with TestClient(app) as client:
        assert client.get("/prices/ETH%2FUSDT").status_code == 404
        assert client.get("/candles/BTC%2FUSDT?interval=2m").status_code == 422


def test_price_api_serves_last_known_price_and_reports_health_and_metrics(tmp_path):
    database_url = f"sqlite+aiosqlite:///{tmp_path}/cached.db"

    async def seed_database():
        engine = create_async_engine(database_url)
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        async with sessions() as session:
            session.add(
                MarketPrice(
                    symbol="BTC/USDT",
                    price=Decimal("65000"),
                    timestamp=datetime(2026, 12, 1, 10, 0, tzinfo=UTC),
                )
            )
            await session.commit()
        await engine.dispose()

    asyncio.run(seed_database())
    app = create_app(
        settings=Settings(database_url=database_url, symbols="BTC/USDT"),
        exchange=FakeExchange(),
        start_poller=False,
    )
    with TestClient(app) as client:
        price = client.get("/prices/BTC%2FUSDT")
        assert price.status_code == 200
        assert price.json()["price"] == "65000.000000000000"
        assert price.json()["cached"] is True
        health = client.get("/health", headers={"X-Request-ID": "health-test"})
        assert health.status_code == 200
        assert health.headers["X-Request-ID"] == "health-test"
        assert client.get("/metrics").status_code == 200
