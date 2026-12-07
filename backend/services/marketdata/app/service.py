import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.metrics import exchange_fetch_duration, exchange_fetch_errors
from app.models import MarketCandle, MarketPrice

logger = logging.getLogger("atb.marketdata")


class MarketDataUnavailable(Exception):
    pass


def parse_ticker_price(ticker: dict[str, Any]) -> Decimal:
    value = ticker.get("last")
    try:
        price = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as error:
        raise ValueError("Exchange returned an invalid ticker price") from error
    if not price.is_finite() or price <= 0:
        raise ValueError("Exchange returned an invalid ticker price")
    return price


def parse_ohlcv(symbol: str, interval: str, rows: Sequence[Sequence[Any]]) -> list[MarketCandle]:
    candles = []
    for row in rows:
        if len(row) < 6:
            raise ValueError("Exchange returned an incomplete OHLCV row")
        try:
            values = [Decimal(str(value)) for value in row[1:6]]
        except (InvalidOperation, TypeError, ValueError) as error:
            raise ValueError("Exchange returned a non-numeric OHLCV value") from error
        if not all(value.is_finite() for value in values):
            raise ValueError("Exchange returned a non-finite OHLCV value")
        candle_open, candle_high, candle_low, candle_close, volume = values
        if (
            min(candle_open, candle_high, candle_low, candle_close) <= 0
            or volume < 0
            or candle_high < max(candle_open, candle_close, candle_low)
            or candle_low > min(candle_open, candle_close, candle_high)
        ):
            raise ValueError("Exchange returned inconsistent OHLCV values")
        timestamp = datetime.fromtimestamp(float(row[0]) / 1000, tz=UTC)
        candles.append(
            MarketCandle(
                symbol=symbol,
                interval=interval,
                timestamp=timestamp,
                open=values[0],
                high=values[1],
                low=values[2],
                close=values[3],
                volume=values[4],
            )
        )
    return candles


async def with_retry(
    operation: str,
    request: Callable[[], Awaitable[Any]],
    settings: Settings,
) -> Any:
    for attempt in range(settings.retries + 1):
        started = time.monotonic()
        try:
            result = await asyncio.wait_for(request(), timeout=settings.request_timeout_seconds)
            return result
        except Exception as error:
            if attempt == settings.retries:
                exchange_fetch_errors.labels(operation).inc()
                logger.warning(
                    "exchange request failed",
                    extra={
                        "operation": operation,
                        "attempts": attempt + 1,
                        "error": str(error),
                    },
                    exc_info=True,
                )
                message = f"Exchange {operation} failed after {attempt + 1} attempts"
                raise MarketDataUnavailable(message) from error
            await asyncio.sleep(settings.retry_backoff_seconds * (2**attempt))
        finally:
            exchange_fetch_duration.labels(operation).observe(time.monotonic() - started)
    raise RuntimeError("Retry loop exited unexpectedly")


async def store_candles(session: AsyncSession, candles: Sequence[MarketCandle]) -> None:
    if not candles:
        return
    symbol = candles[0].symbol
    interval = candles[0].interval
    timestamps = [candle.timestamp for candle in candles]
    existing_rows = await session.scalars(
        select(MarketCandle).where(
            MarketCandle.symbol == symbol,
            MarketCandle.interval == interval,
            MarketCandle.timestamp.in_(timestamps),
        )
    )
    existing_by_timestamp = {
        row.timestamp.replace(tzinfo=UTC) if row.timestamp.tzinfo is None else row.timestamp: row
        for row in existing_rows
    }
    for candle in candles:
        existing = existing_by_timestamp.get(candle.timestamp)
        if existing is None:
            session.add(candle)
        else:
            existing.open = candle.open
            existing.high = candle.high
            existing.low = candle.low
            existing.close = candle.close
            existing.volume = candle.volume
    await session.commit()


async def poll_symbol(
    symbol: str,
    exchange: Any,
    session: AsyncSession,
    settings: Settings,
    failed_price_symbols: set[str],
) -> None:
    try:
        ticker = await with_retry(
            "ticker",
            lambda: exchange.fetch_ticker(symbol),
            settings,
        )
        try:
            price = parse_ticker_price(ticker)
        except ValueError as error:
            exchange_fetch_errors.labels("ticker").inc()
            logger.warning("exchange returned invalid ticker data", extra={"symbol": symbol}, exc_info=True)
            raise MarketDataUnavailable("Exchange returned an invalid ticker price") from error
        timestamp = datetime.now(UTC)
        stored_price = await session.get(MarketPrice, symbol)
        if stored_price is None:
            session.add(MarketPrice(symbol=symbol, price=price, timestamp=timestamp))
        else:
            stored_price.price = price
            stored_price.timestamp = timestamp
        await session.commit()
        failed_price_symbols.discard(symbol)
    except Exception:
        failed_price_symbols.add(symbol)
        raise

    try:
        rows = await with_retry(
            "ohlcv",
            lambda: exchange.fetch_ohlcv(symbol, settings.poll_timeframe, limit=100),
            settings,
        )
        candles = parse_ohlcv(symbol, settings.poll_timeframe, rows)
    except ValueError as error:
        exchange_fetch_errors.labels("ohlcv").inc()
        logger.warning("exchange returned invalid OHLCV data", extra={"symbol": symbol}, exc_info=True)
        raise MarketDataUnavailable("Exchange returned invalid OHLCV data") from error
    await store_candles(session, candles)


async def get_cached_price(session: AsyncSession, symbol: str) -> MarketPrice | None:
    return await session.get(MarketPrice, symbol)


async def get_cached_candles(
    session: AsyncSession, symbol: str, interval: str, limit: int
) -> list[MarketCandle]:
    result = await session.scalars(
        select(MarketCandle)
        .where(MarketCandle.symbol == symbol, MarketCandle.interval == interval)
        .order_by(MarketCandle.timestamp.desc())
        .limit(limit)
    )
    return list(reversed(result.all()))


async def refresh_candles(
    symbol: str,
    interval: str,
    limit: int,
    exchange: Any,
    session: AsyncSession,
    settings: Settings,
) -> list[MarketCandle]:
    rows = await with_retry(
        "ohlcv",
        lambda: exchange.fetch_ohlcv(symbol, interval, limit=limit),
        settings,
    )
    try:
        candles = parse_ohlcv(symbol, interval, rows)
    except ValueError as error:
        exchange_fetch_errors.labels("ohlcv").inc()
        logger.warning("exchange returned invalid OHLCV data", extra={"symbol": symbol}, exc_info=True)
        raise MarketDataUnavailable("Exchange returned invalid OHLCV data") from error
    await store_candles(session, candles)
    return await get_cached_candles(session, symbol, interval, limit)


async def poll_forever(
    symbols: list[str],
    exchange: Any,
    session_factory: Callable[[], AsyncSession],
    settings: Settings,
    failed_price_symbols: set[str],
) -> None:
    while True:
        cycle_started = time.monotonic()
        for symbol in symbols:
            try:
                async with session_factory() as session:
                    await poll_symbol(symbol, exchange, session, settings, failed_price_symbols)
            except Exception:
                logger.exception("market data poll failed", extra={"symbol": symbol})
        remaining = settings.poll_interval_seconds - (time.monotonic() - cycle_started)
        await asyncio.sleep(max(0, remaining))


async def check_database(session: AsyncSession) -> None:
    await session.execute(select(1))
