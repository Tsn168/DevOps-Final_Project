"""Application factory: wires settings, database, clients, scheduler and routes."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from prometheus_fastapi_instrumentator import Instrumentator

from app import models  # noqa: F401 - registers tables on Base.metadata
from app.api import router
from app.clients import MarketDataClient, MarketDataSource, OrderPlacer, TradingClient
from app.config import Settings
from app.db import Base, make_engine, make_session_factory
from app.events import EventPublisher, NullPublisher, RabbitMQPublisher
from app.logging import RequestLoggingMiddleware, configure_logging
from app.repository import seed_default_strategy
from app.scheduler import EvaluationScheduler


def create_app(
    settings: Settings | None = None,
    *,
    market_client: MarketDataSource | None = None,
    order_placer: OrderPlacer | None = None,
    publisher: EventPublisher | None = None,
) -> FastAPI:
    settings = settings or Settings()
    configure_logging(settings.service_name, settings.log_level)

    engine = make_engine(settings.database_url)
    Base.metadata.create_all(engine)  # keep local/dev zero-setup; Alembic owns prod migrations
    session_factory = make_session_factory(engine)

    market = market_client or MarketDataClient(
        settings.market_data_url,
        timeout=settings.http_timeout_seconds,
        retries=settings.http_retries,
    )
    placer = order_placer or TradingClient(
        settings.trading_url,
        timeout=settings.http_timeout_seconds,
        retries=settings.http_retries,
    )
    event_publisher = publisher or (
        RabbitMQPublisher(settings.rabbitmq_url, settings.events_exchange)
        if settings.rabbitmq_url
        else NullPublisher()
    )
    scheduler = EvaluationScheduler(settings, session_factory, market, placer, event_publisher)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        with session_factory() as session:
            seed_default_strategy(session)
        await event_publisher.start()
        if settings.start_scheduler:
            await scheduler.start()
        try:
            yield
        finally:
            await scheduler.stop()
            await event_publisher.close()
            engine.dispose()

    app = FastAPI(
        title="ATB Strategy Service",
        version="0.1.0",
        description="SMA crossover strategy engine (paper trading).",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.market_client = market
    app.state.order_placer = placer
    app.state.publisher = event_publisher

    app.add_middleware(RequestLoggingMiddleware)
    Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)
    app.include_router(router)
    return app
