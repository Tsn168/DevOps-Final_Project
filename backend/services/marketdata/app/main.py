import asyncio
import contextvars
import json
import logging
import sys
import time
import uuid
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime
from typing import Any

import ccxt.async_support as ccxt
from fastapi import FastAPI, HTTPException, Query, Request
from prometheus_fastapi_instrumentator import Instrumentator
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import Settings, get_settings
from app.models import Base
from app.schemas import CandleResponse, PriceResponse
from app.service import (
    MarketDataUnavailable,
    check_database,
    get_cached_candles,
    get_cached_price,
    poll_forever,
    refresh_candles,
)
from app.symbols import resolve_symbol

VALID_TIMEFRAMES = {"1m", "3m", "5m", "15m", "30m", "1h", "2h", "4h", "6h", "8h", "12h", "1d", "3d", "1w"}
request_id_context: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "marketdata_request_id", default=None
)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname.lower(),
            "service": "market-data",
            "message": record.getMessage(),
        }
        for key in ("request_id", "symbol", "operation", "attempts", "error"):
            if hasattr(record, key):
                data[key] = getattr(record, key)
        request_id = data.get("request_id") or request_id_context.get()
        if request_id:
            data["request_id"] = request_id
        if record.exc_info:
            data["exception"] = self.formatException(record.exc_info)
        return json.dumps(data)


def configure_logging() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)


def create_binance_exchange(config: Settings) -> Any:
    exchange = ccxt.binance(
        {
            "enableRateLimit": True,
            "timeout": int(config.request_timeout_seconds * 1000),
        }
    )
    exchange.urls["api"]["public"] = config.binance_api_url.rstrip("/")
    return exchange


def create_app(
    settings: Settings | None = None,
    exchange: Any | None = None,
    start_poller: bool = True,
) -> FastAPI:
    config = settings or get_settings()
    engine = create_async_engine(config.database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    failed_price_symbols: set[str] = set(config.tracked_symbols)
    candle_refresh_at: dict[tuple[str, str], float] = {}

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        configure_logging()
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

        active_exchange = exchange or create_binance_exchange(config)
        app.state.exchange = active_exchange
        app.state.failed_price_symbols = failed_price_symbols
        app.state.session_factory = session_factory
        app.state.candle_refresh_at = candle_refresh_at
        poll_task = (
            asyncio.create_task(
                poll_forever(
                    config.tracked_symbols,
                    active_exchange,
                    session_factory,
                    config,
                    failed_price_symbols,
                )
            )
            if start_poller
            else None
        )
        try:
            yield
        finally:
            if poll_task is not None:
                poll_task.cancel()
                with suppress(asyncio.CancelledError):
                    await poll_task
            await active_exchange.close()
            await engine.dispose()

    app = FastAPI(title="Market Data Service", version="0.1.0", lifespan=lifespan)
    instrumentator = Instrumentator()
    instrumentator.instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        token = request_id_context.set(request_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            request_id_context.reset(token)

    @app.get("/symbols", response_model=list[str])
    async def list_symbols() -> list[str]:
        return config.tracked_symbols

    @app.get("/prices/{symbol:path}", response_model=PriceResponse)
    async def read_price(symbol: str, request: Request) -> PriceResponse:
        normalized_symbol = resolve_symbol(symbol, config.tracked_symbols)
        if normalized_symbol is None:
            raise HTTPException(status_code=404, detail="Symbol is not configured")
        async with session_factory() as session:
            result = await get_cached_price(session, normalized_symbol)
        if result is None:
            raise HTTPException(status_code=503, detail="No cached price is available yet")
        stale = (datetime.now(UTC) - result.timestamp.replace(tzinfo=UTC)).total_seconds()
        return PriceResponse(
            symbol=result.symbol,
            price=result.price,
            timestamp=result.timestamp,
            cached=normalized_symbol in request.app.state.failed_price_symbols
            or stale > config.poll_interval_seconds * 2,
        )

    @app.get("/candles/{symbol:path}", response_model=list[CandleResponse])
    async def read_candles(
        symbol: str,
        request: Request,
        interval: str = Query(default="1m"),
        limit: int = Query(default=100, ge=1, le=1000),
    ) -> list[CandleResponse]:
        normalized_symbol = resolve_symbol(symbol, config.tracked_symbols)
        if normalized_symbol is None:
            raise HTTPException(status_code=404, detail="Symbol is not configured")
        if interval not in VALID_TIMEFRAMES:
            raise HTTPException(status_code=422, detail="Unsupported candle interval")
        async with session_factory() as session:
            cached = await get_cached_candles(session, normalized_symbol, interval, limit)
            refresh_key = (normalized_symbol, interval)
            now = time.monotonic()
            refresh_due = (
                now - request.app.state.candle_refresh_at.get(refresh_key, 0) >= config.poll_interval_seconds
            )
            if not refresh_due:
                if cached:
                    return cached
                raise HTTPException(
                    status_code=503,
                    detail="Exchange unavailable and no cached candles are available",
                )
            request.app.state.candle_refresh_at[refresh_key] = now
            try:
                candles = await refresh_candles(
                    normalized_symbol,
                    interval,
                    limit,
                    request.app.state.exchange,
                    session,
                    config,
                )
                request.app.state.candle_refresh_at[refresh_key] = time.monotonic()
                return candles
            except MarketDataUnavailable:
                request.app.state.candle_refresh_at[refresh_key] = time.monotonic()
                if cached:
                    return cached
                raise HTTPException(
                    status_code=503,
                    detail="Exchange unavailable and no cached candles are available",
                ) from None

    @app.get("/health")
    async def health() -> dict[str, str]:
        async with session_factory() as session:
            try:
                await check_database(session)
            except Exception:
                logging.getLogger("atb.marketdata").exception("database health check failed")
                raise HTTPException(status_code=503, detail="Database unavailable") from None
        return {"status": "ok"}

    return app


app = create_app()
