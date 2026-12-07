"""Application factory: wires settings, database, clients and routes."""

from contextlib import asynccontextmanager
from decimal import Decimal

from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from prometheus_fastapi_instrumentator import Instrumentator

from app import models  # noqa: F401 - registers tables on Base.metadata
from app.api import router
from app.config import Settings
from app.db import Base, make_engine, make_session_factory
from app.logging import RequestLoggingMiddleware, configure_logging
from app.market import MarketDataClient
from app.repository import ensure_account
from app.service import refresh_equity_gauge


def create_app(
    settings: Settings | None = None,
    *,
    market_client: MarketDataClient | None = None,
) -> FastAPI:
    settings = settings or Settings()
    configure_logging(settings.service_name, settings.log_level)

    engine = make_engine(settings.database_url)
    Base.metadata.create_all(engine)  # keep local/dev zero-setup; Alembic owns prod migrations
    session_factory = make_session_factory(engine)

    market = market_client or MarketDataClient(
        settings.market_data_url,
        timeout=settings.http_timeout_s,
        retries=settings.http_retries,
    )
    # Last known mark price per symbol; lets /positions and /performance degrade
    # to a sensible number instead of a 500 when Market Data is down (README §4.3).
    marks: dict[str, Decimal] = {}

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        with session_factory() as session:
            ensure_account(session, settings.starting_balance)
            refresh_equity_gauge(session, settings)
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(
        title="ATB Portfolio Service",
        version="0.1.0",
        description="Virtual balances, positions, trade ledger and PnL (paper trading).",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.market_client = market
    app.state.marks = marks

    app.add_middleware(RequestLoggingMiddleware)
    instrumentator = Instrumentator().instrument(app)

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        # Refresh before exposition so atb_portfolio_equity_usd is never stale.
        with session_factory() as session:
            refresh_equity_gauge(session, settings, marks)
        return Response(generate_latest(instrumentator.registry), media_type=CONTENT_TYPE_LATEST)

    app.include_router(router)
    return app
