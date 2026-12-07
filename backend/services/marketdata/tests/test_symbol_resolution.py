import asyncio
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import Settings
from app.main import create_app
from app.models import Base, MarketPrice
from app.symbols import resolve_symbol


class FakeExchange:
    async def fetch_ohlcv(self, symbol, interval, limit):
        return [[1_765_000_000_000, "10", "12", "9", "11", "2"]]

    async def close(self):
        return None


def seed_price(database_url: str, symbol: str = "BTC/USDT") -> None:
    async def seed():
        engine = create_async_engine(database_url)
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        async with sessions() as session:
            session.add(
                MarketPrice(
                    symbol=symbol,
                    price=Decimal("65000"),
                    timestamp=datetime(2026, 12, 1, 10, 0, tzinfo=UTC),
                )
            )
            await session.commit()
        await engine.dispose()

    asyncio.run(seed())


def build_app(database_url: str, symbols: str = "BTC/USDT"):
    return create_app(
        settings=Settings(database_url=database_url, symbols=symbols),
        exchange=FakeExchange(),
        start_poller=False,
    )


@pytest.mark.parametrize(
    "requested",
    ["BTC/USDT", "BTCUSDT", "btcusdt", " btcusdt ", "Btc/Usdt"],
)
def test_resolve_symbol_accepts_slashless_and_mixed_case_spellings(requested):
    assert resolve_symbol(requested, ["BTC/USDT", "ETH/USDT"]) == "BTC/USDT"


@pytest.mark.parametrize("requested", ["DOGE/USDT", ""])
def test_resolve_symbol_returns_none_for_unknown_or_empty(requested):
    assert resolve_symbol(requested, ["BTC/USDT", "ETH/USDT"]) is None


def test_resolve_symbol_treats_ambiguous_match_as_not_configured():
    assert resolve_symbol("BTCUSDT", ["BTC/USDT", "btc/usdt"]) is None


def test_slashless_price_request_resolves_to_configured_symbol(tmp_path):
    database_url = f"sqlite+aiosqlite:///{tmp_path}/price.db"
    seed_price(database_url)

    with TestClient(build_app(database_url)) as client:
        for path in ("/prices/BTCUSDT", "/prices/BTC%2FUSDT", "/prices/btcusdt"):
            response = client.get(path)
            assert response.status_code == 200, path
            assert response.json()["symbol"] == "BTC/USDT", path

        unknown = client.get("/prices/DOGE/USDT")
        assert unknown.status_code == 404
        assert unknown.json()["detail"] == "Symbol is not configured"


def test_slashless_candle_request_resolves_to_configured_symbol(tmp_path):
    app = build_app(f"sqlite+aiosqlite:///{tmp_path}/candles.db")

    with TestClient(app) as client:
        for path in (
            "/candles/BTCUSDT?interval=1m&limit=5",
            "/candles/BTC%2FUSDT?interval=1m&limit=5",
            "/candles/btcusdt?interval=1m&limit=5",
        ):
            response = client.get(path)
            assert response.status_code == 200, path
            assert len(response.json()) == 1

        unknown = client.get("/candles/DOGE/USDT?interval=1m&limit=5")
        assert unknown.status_code == 404
        assert unknown.json()["detail"] == "Symbol is not configured"


def test_invalid_candle_interval_is_still_rejected(tmp_path):
    app = build_app(f"sqlite+aiosqlite:///{tmp_path}/interval.db")

    with TestClient(app) as client:
        response = client.get("/candles/BTCUSDT?interval=bogus")
        assert response.status_code == 422
        assert response.json()["detail"] == "Unsupported candle interval"


def test_resolved_symbol_without_cached_price_still_returns_503(tmp_path):
    app = build_app(f"sqlite+aiosqlite:///{tmp_path}/empty.db")

    with TestClient(app) as client:
        response = client.get("/prices/BTCUSDT")
        assert response.status_code == 503
        assert response.json()["detail"] == "No cached price is available yet"
