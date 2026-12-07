"""FastAPI app. Run locally: uvicorn app.main:app --reload

Temporary until backend/service-template/ (A0, Inike) exists; then /health,
/metrics and JSON logging come from the template.
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from app.api import router
from app.clients import MarketDataClient, PortfolioClient
from app.config import Settings
from app.domain.broker import PaperBroker
from app.publisher import LogPublisher
from app.service import TradingService


def create_app(service: TradingService | None = None, settings: Settings | None = None) -> FastAPI:
    """Pass `service` in tests; otherwise one is built from environment settings."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if service is not None:
            app.state.service = service
            yield
            return

        cfg = settings or Settings.from_env()
        timeout = httpx.Timeout(cfg.http_timeout_s)
        async with (
            httpx.AsyncClient(base_url=cfg.market_data_url, timeout=timeout) as market_http,
            httpx.AsyncClient(base_url=cfg.portfolio_url, timeout=timeout) as portfolio_http,
        ):
            app.state.service = TradingService(
                market=MarketDataClient("market-data", market_http, cfg.http_retries),
                portfolio=PortfolioClient("portfolio", portfolio_http, cfg.http_retries),
                broker=PaperBroker(fee_pct=cfg.fee_pct, slippage_pct=cfg.slippage_pct),
                publisher=LogPublisher(),
            )
            yield

    app = FastAPI(title="Trading (Order Execution) Service", version="0.1.0", lifespan=lifespan)
    app.include_router(router)

    @app.get("/health")
    def health() -> dict[str, str]:
        # No database yet; once trading-db exists this returns 503 when it is unreachable.
        return {"status": "ok"}

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return app


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
app = create_app()
