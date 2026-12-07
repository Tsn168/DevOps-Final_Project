"""Application factory: wires settings, database, Telegram, consumer and routes."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from prometheus_fastapi_instrumentator import Instrumentator

from app import models  # noqa: F401 - registers tables on Base.metadata
from app.api import router
from app.config import Settings
from app.consumer import EventConsumer
from app.db import Base, make_engine, make_session_factory
from app.logging import RequestLoggingMiddleware, configure_logging
from app.portfolio import PerformanceSource, PortfolioClient
from app.repository import get_or_create_settings
from app.summary import DailySummaryLoop
from app.telegram import HttpTelegramSender, TelegramSender


def create_app(
    settings: Settings | None = None,
    *,
    telegram_sender: TelegramSender | None = None,
    portfolio_client: PerformanceSource | None = None,
    consumer: EventConsumer | None = None,
) -> FastAPI:
    settings = settings or Settings()
    configure_logging(settings.service_name, settings.log_level)

    engine = make_engine(settings.database_url)
    Base.metadata.create_all(engine)  # keep local/dev zero-setup; Alembic owns prod migrations
    session_factory = make_session_factory(engine)

    telegram = telegram_sender or HttpTelegramSender(
        settings.telegram_bot_token, api_base=settings.telegram_api_base
    )
    portfolio = portfolio_client or PortfolioClient(
        settings.portfolio_url,
        timeout=settings.http_timeout_seconds,
        retries=settings.http_retries,
    )
    event_consumer = consumer or EventConsumer(settings, session_factory, telegram)
    summary_loop = DailySummaryLoop(settings, session_factory, portfolio, telegram)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        with session_factory() as session:
            get_or_create_settings(session)
        if settings.start_consumer:
            await event_consumer.start()
        if settings.daily_summary_enabled:
            await summary_loop.start()
        try:
            yield
        finally:
            await summary_loop.stop()
            await event_consumer.stop()
            engine.dispose()

    app = FastAPI(
        title="ATB Notification Service",
        version="0.1.0",
        description="Turns trading events into Telegram messages (paper trading).",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.telegram = telegram
    app.state.portfolio = portfolio

    app.add_middleware(RequestLoggingMiddleware)
    Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)
    app.include_router(router)
    return app
