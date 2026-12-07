from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import Settings
from app.models import Base
from app.service import (
    MarketDataUnavailable,
    get_cached_candles,
    parse_ohlcv,
    parse_ticker_price,
    refresh_candles,
    store_candles,
    with_retry,
)


def test_parses_exchange_price_and_ohlcv_as_decimal():
    assert parse_ticker_price({"last": "67234.125"}) == Decimal("67234.125")

    candle = parse_ohlcv(
        "BTC/USDT",
        "1m",
        [[1_765_000_000_000, "10.1", "12", "9", "11.25", "7.5"]],
    )[0]
    assert candle.open == Decimal("10.1")
    assert candle.close == Decimal("11.25")
    assert candle.volume == Decimal("7.5")
    assert candle.timestamp.tzinfo is not None


def test_rejects_invalid_ticker_price():
    with pytest.raises(ValueError, match="invalid ticker price"):
        parse_ticker_price({"last": None})


@pytest.mark.asyncio
async def test_retries_exchange_errors_before_returning():
    settings = Settings(retries=1, retry_backoff_seconds=0)
    calls = 0

    async def request():
        nonlocal calls
        calls += 1
        if calls == 1:
            raise TimeoutError("temporary")
        return "ok"

    assert await with_retry("ticker", request, settings) == "ok"
    assert calls == 2


@pytest.mark.asyncio
async def test_failed_refresh_leaves_cached_candles_available(tmp_path):
    database = create_async_engine(f"sqlite+aiosqlite:///{tmp_path}/market.db")
    sessions = async_sessionmaker(database, expire_on_commit=False)
    async with database.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    async with sessions() as session:
        await session.run_sync(
            lambda sync_session: sync_session.add_all(
                parse_ohlcv(
                    "BTC/USDT",
                    "1m",
                    [[1_765_000_000_000, "10", "12", "9", "11", "2"]],
                )
            )
        )
        await session.commit()

    class BrokenExchange:
        async def fetch_ohlcv(self, symbol, interval, limit):
            raise TimeoutError("exchange unavailable")

    async with sessions() as session:
        with pytest.raises(MarketDataUnavailable):
            await refresh_candles(
                "BTC/USDT",
                "1m",
                100,
                BrokenExchange(),
                session,
                Settings(retries=0, retry_backoff_seconds=0),
            )
        cached = await get_cached_candles(session, "BTC/USDT", "1m", 100)

    await database.dispose()
    assert len(cached) == 1
    assert cached[0].close == Decimal("11")


@pytest.mark.asyncio
async def test_candle_updates_replace_same_timestamp_instead_of_duplicating(tmp_path):
    database = create_async_engine(f"sqlite+aiosqlite:///{tmp_path}/updates.db")
    sessions = async_sessionmaker(database, expire_on_commit=False)
    async with database.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    original = parse_ohlcv("BTC/USDT", "1m", [[1_765_000_000_000, "10", "12", "9", "11", "2"]])
    updated = parse_ohlcv("BTC/USDT", "1m", [[1_765_000_000_000, "10", "13", "9", "12", "3"]])
    async with sessions() as session:
        await store_candles(session, original)
        await store_candles(session, updated)
        cached = await get_cached_candles(session, "BTC/USDT", "1m", 100)

    await database.dispose()
    assert len(cached) == 1
    assert cached[0].close == Decimal("12")
