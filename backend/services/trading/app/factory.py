"""Application factory: wires settings, database, clients, publisher and routes."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from prometheus_fastapi_instrumentator import Instrumentator

from app.api import router
from app.clients import MarketDataClient, PortfolioClient
from app.config import Settings
from app.db import Base, make_engine, make_session_factory
from app.domain.broker import BrokerAdapter, PaperBroker
from app.logging import RequestLoggingMiddleware, configure_logging
from app.publisher import EventPublisher, LogPublisher, RabbitMQPublisher
from app.service import TradingService
from app.store import OrderStore, RiskRulesStore


def create_app(
    settings: Settings | None = None,
    *,
    market: MarketDataClient | None = None,
    portfolio: PortfolioClient | None = None,
    publisher: EventPublisher | None = None,
    broker: BrokerAdapter | None = None,
) -> FastAPI:
    """Tests pass fake clients/publisher; otherwise everything is built from settings."""
    settings = settings or Settings()
    configure_logging(settings.service_name, settings.log_level)

    engine = make_engine(settings.database_url)
    Base.metadata.create_all(engine)  # zero-setup for local runs; in Docker, Alembic runs first
    session_factory = make_session_factory(engine)

    owned_http: list[httpx.AsyncClient] = []  # clients created here, closed on shutdown

    def http_client(base_url: str) -> httpx.AsyncClient:
        client = httpx.AsyncClient(base_url=base_url, timeout=httpx.Timeout(settings.http_timeout_s))
        owned_http.append(client)
        return client

    market = market or MarketDataClient(
        "market-data", http_client(settings.market_data_url), settings.http_retries
    )
    portfolio = portfolio or PortfolioClient(
        "portfolio", http_client(settings.portfolio_url), settings.http_retries
    )
    publisher = publisher or (
        RabbitMQPublisher(settings.rabbitmq_url, settings.events_exchange)
        if settings.rabbitmq_url
        else LogPublisher()
    )
    service = TradingService(
        market=market,
        portfolio=portfolio,
        broker=broker or PaperBroker(fee_pct=settings.fee_pct, slippage_pct=settings.slippage_pct),
        publisher=publisher,
        orders=OrderStore(session_factory),
        rules=RiskRulesStore(session_factory),
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        service.rules.seed()
        await publisher.start()
        try:
            yield
        finally:
            await publisher.close()
            for client in owned_http:
                await client.aclose()
            engine.dispose()

    app = FastAPI(title="Trading (Order Execution) Service", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.service = service

    app.add_middleware(RequestLoggingMiddleware)
    # Request rate / errors / latency; the default registry also carries atb_orders_total.
    Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)
    app.include_router(router)
    return app
