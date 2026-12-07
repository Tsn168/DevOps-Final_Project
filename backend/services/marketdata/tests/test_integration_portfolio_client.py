"""Integration: Portfolio's real Market Data client against our real router.

Portfolio's own tests mock the transport, so they cannot see Market Data's
routing. This test drives the real client from
`backend/services/portfolio/app/market.py` against the real app built by
`app.main.create_app`, through `httpx.ASGITransport`.

Both services use a package literally named `app`, so Portfolio's modules are
imported once through a temporary `sys.modules` swap (the inverse of
`portfolio/tests/test_integration_trading_contract.py`). The swap is undone in
`finally`, before any test runs, so it cannot leak into other test modules.

The bug this guards: `market_symbol()` turns `BTC/USDT` into `BTCUSDT`, and
Market Data used to accept only the configured `BTC/USDT`, answering 404.
"""

from __future__ import annotations

import contextlib
import importlib.util
import sys
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from app.config import Settings as MarketDataSettings
from app.main import create_app
from app.models import MarketPrice

PORTFOLIO_ROOT = Path(__file__).resolve().parents[2] / "portfolio"
SEEDED_PRICE = Decimal("65000")
REQUEST_PREFIX = "http://market-data"


class FakeExchange:
    """The exchange is never polled here; only `close()` is needed."""

    async def fetch_ohlcv(self, symbol, interval, limit):  # pragma: no cover - poller is off
        raise AssertionError("the poller must stay disabled in this test")

    async def fetch_ticker(self, symbol):  # pragma: no cover - poller is off
        raise AssertionError("the poller must stay disabled in this test")

    async def close(self) -> None:
        return None


def _load_portfolio():
    """Import Portfolio's `app` package without losing Market Data's.

    Returns a namespace holding Portfolio's `market`, `service` and `models`
    modules, or None when the sibling service is not importable here. The
    original `app*` entries are restored in `finally`, so the swap lasts only
    for the duration of these imports.
    """
    if not (PORTFOLIO_ROOT / "app" / "market.py").is_file():
        return None
    if importlib.util.find_spec("tenacity") is None:
        # tenacity is declared by Portfolio (app/market.py imports it) but not
        # by Market Data; without it the real client cannot be imported at all.
        return None

    saved = {
        name: module for name, module in sys.modules.items() if name == "app" or name.startswith("app.")
    }
    for name in saved:
        del sys.modules[name]
    sys.path.insert(0, str(PORTFOLIO_ROOT))
    try:
        return SimpleNamespace(
            market=importlib.import_module("app.market"),
            service=importlib.import_module("app.service"),
            models=importlib.import_module("app.models"),
        )
    finally:
        sys.path.remove(str(PORTFOLIO_ROOT))
        for name in [name for name in sys.modules if name == "app" or name.startswith("app.")]:
            del sys.modules[name]
        sys.modules.update(saved)


PORTFOLIO = _load_portfolio()
needs_portfolio = pytest.mark.skipif(
    PORTFOLIO is None,
    reason="portfolio service (or its tenacity dependency) is not importable from here",
)


@contextlib.asynccontextmanager
async def running_market_data(tmp_path: Path, symbols: str = "BTC/USDT"):
    """Market Data's real app with its real lifespan (schema created, poller off).

    `httpx.ASGITransport` does not run the lifespan, so it is entered explicitly;
    that is what populates `app.state.session_factory` and friends.
    """
    app = create_app(
        settings=MarketDataSettings(
            database_url=f"sqlite+aiosqlite:///{tmp_path}/md.db",
            symbols=symbols,
        ),
        exchange=FakeExchange(),
        start_poller=False,
    )
    async with app.router.lifespan_context(app):
        yield app


async def seed_price(app, symbol: str = "BTC/USDT", price: Decimal = SEEDED_PRICE) -> None:
    """Write a cached `MarketPrice` row through the app's own session factory."""
    async with app.state.session_factory() as session:
        session.add(MarketPrice(symbol=symbol, price=price, timestamp=datetime.now(UTC)))
        await session.commit()


def portfolio_client(transport_app: Any, *, retries: int = 0):
    """Portfolio's real `MarketDataClient`, wired straight into an ASGI app."""
    return PORTFOLIO.market.MarketDataClient(
        REQUEST_PREFIX,
        timeout=1.0,
        retries=retries,
        transport=httpx.ASGITransport(app=transport_app),
    )


class RecordingASGI:
    """Transparent ASGI wrapper that records what actually crossed the wire."""

    def __init__(self, app: Any) -> None:
        self.app = app
        self.requests: list[dict[str, Any]] = []

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        record: dict[str, Any] = {
            "method": scope["method"],
            "path": scope["path"],
            "headers": {
                key.decode().lower(): value.decode() for key, value in scope.get("headers", [])
            },
            "status": None,
            "response_headers": {},
        }

        async def send_wrapper(message) -> None:
            if message["type"] == "http.response.start":
                record["status"] = message["status"]
                record["response_headers"] = {
                    key.decode().lower(): value.decode() for key, value in message.get("headers", [])
                }
            await send(message)

        self.requests.append(record)
        await self.app(scope, receive, send_wrapper)


# ---------------------------------------------------------------------------
# Guard that needs nothing from Portfolio: the router accepts the wire form.
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_real_router_accepts_the_slashless_form_portfolio_sends(tmp_path):
    """`GET /prices/BTCUSDT` (what Portfolio sends) must resolve, not 404."""
    async with running_market_data(tmp_path) as app, httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url=REQUEST_PREFIX
    ) as wire:
        await seed_price(app)

        slashless = await wire.get("/prices/BTCUSDT")
        assert slashless.status_code == 200
        assert slashless.json()["symbol"] == "BTC/USDT"

        display = await wire.get("/prices/BTC%2FUSDT")
        assert display.status_code == 200
        assert Decimal(display.json()["price"]) == SEEDED_PRICE

        unknown = await wire.get("/prices/DOGEUSDT")
        assert unknown.status_code == 404


# ---------------------------------------------------------------------------
# 1 & 2: the real client reads the seeded price, whatever spelling it is given.
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@needs_portfolio
async def test_client_reads_seeded_price_through_the_real_router(tmp_path):
    async with running_market_data(tmp_path) as app:
        await seed_price(app)
        price = await portfolio_client(app).get_price("BTC/USDT", "req-seeded")

    assert isinstance(price, Decimal)
    assert price == SEEDED_PRICE


@pytest.mark.asyncio
@needs_portfolio
@pytest.mark.parametrize("spelling", ["BTC/USDT", "BTCUSDT", "btc/usdt"])
async def test_every_spelling_the_client_accepts_reaches_the_same_price(tmp_path, spelling):
    async with running_market_data(tmp_path) as app:
        await seed_price(app)
        recorder = RecordingASGI(app)
        price = await portfolio_client(recorder).get_price(spelling, "req-spelling")

    assert price == SEEDED_PRICE
    # The observable wire contract: Portfolio strips the slash (whatever the
    # caller's spelling and case) and Market Data still resolves the pair.
    assert recorder.requests[-1]["path"] == f"/prices/{spelling.replace('/', '')}"
    assert "/" not in recorder.requests[-1]["path"].removeprefix("/prices/")
    assert recorder.requests[-1]["status"] == 200


@pytest.mark.asyncio
@needs_portfolio
async def test_market_data_answer_keeps_the_configured_display_symbol(tmp_path):
    async with running_market_data(tmp_path) as app, httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url=REQUEST_PREFIX
    ) as wire:
        await seed_price(app)
        response = await wire.get("/prices/BTCUSDT")

    assert response.status_code == 200
    assert response.json()["symbol"] == "BTC/USDT"


# ---------------------------------------------------------------------------
# 3 & 4: real error statuses surface as `MarketDataUnavailable`, never a fake price.
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@needs_portfolio
async def test_unknown_symbol_is_a_real_404_not_a_silent_fallback(tmp_path):
    async with running_market_data(tmp_path) as app:
        recorder = RecordingASGI(app)
        with pytest.raises(PORTFOLIO.market.MarketDataUnavailable) as raised:
            await portfolio_client(recorder).get_price("DOGE/USDT", "req-unknown")

    assert "HTTP 404" in str(raised.value)
    assert recorder.requests[-1]["path"] == "/prices/DOGEUSDT"
    assert recorder.requests[-1]["status"] == 404


@pytest.mark.asyncio
@needs_portfolio
async def test_configured_symbol_without_a_cached_price_is_a_real_503(tmp_path):
    async with running_market_data(tmp_path) as app:
        recorder = RecordingASGI(app)
        # retries=1 makes the client's documented retry-on-503 observable.
        with pytest.raises(PORTFOLIO.market.MarketDataUnavailable):
            await portfolio_client(recorder, retries=1).get_price("BTC/USDT", "req-503")

    assert [record["status"] for record in recorder.requests] == [503, 503]


# ---------------------------------------------------------------------------
# 5: the caller's X-Request-ID reaches Market Data and is echoed back.
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@needs_portfolio
@pytest.mark.parametrize(
    ("symbol", "request_id", "expected_status"),
    [("BTC/USDT", "trace-seeded", 200), ("DOGE/USDT", "trace-unknown", 404)],
)
async def test_request_id_is_forwarded_to_market_data(tmp_path, symbol, request_id, expected_status):
    async with running_market_data(tmp_path) as app:
        await seed_price(app)
        recorder = RecordingASGI(app)
        if expected_status == 200:
            await portfolio_client(recorder).get_price(symbol, request_id)
        else:
            with pytest.raises(PORTFOLIO.market.MarketDataUnavailable):
                await portfolio_client(recorder).get_price(symbol, request_id)

    record = recorder.requests[-1]
    assert record["status"] == expected_status
    assert record["headers"]["x-request-id"] == request_id
    assert record["response_headers"]["x-request-id"] == request_id


# ---------------------------------------------------------------------------
# 6: Portfolio degrades end to end through the real client.
# ---------------------------------------------------------------------------


def position(symbol: str = "BTC/USDT", quantity: str = "0.5", entry: str = "60000"):
    return PORTFOLIO.models.Position(
        symbol=symbol,
        quantity=Decimal(quantity),
        avg_entry_price=Decimal(entry),
        realized_pnl=Decimal(0),
    )


def dead_market_client():
    """A real client pointed at a closed port: nothing answers, no mocks."""
    return PORTFOLIO.market.MarketDataClient("http://127.0.0.1:1", timeout=1.0, retries=0)


@pytest.mark.asyncio
@needs_portfolio
async def test_collect_marks_falls_back_to_entry_price_when_market_data_is_dead():
    cache: dict[str, Decimal] = {}
    marks = await PORTFOLIO.service.collect_marks(
        [position()], dead_market_client(), request_id="req-down", cache=cache, strict=False
    )

    assert marks.source == "fallback"
    assert marks.sources == {"BTC/USDT": "fallback"}
    assert marks.prices == {"BTC/USDT": Decimal("60000")}
    assert cache == {}


@pytest.mark.asyncio
@needs_portfolio
async def test_collect_marks_prefers_the_last_known_price_over_the_entry_price():
    cache = {"BTC/USDT": Decimal("58000")}
    marks = await PORTFOLIO.service.collect_marks(
        [position()], dead_market_client(), request_id="req-down", cache=cache, strict=False
    )

    assert marks.source == "fallback"
    assert marks.sources == {"BTC/USDT": "fallback"}
    assert marks.prices == {"BTC/USDT": Decimal("58000")}
    assert cache == {"BTC/USDT": Decimal("58000")}


@pytest.mark.asyncio
@needs_portfolio
async def test_collect_marks_in_strict_mode_raises_instead_of_degrading():
    with pytest.raises(PORTFOLIO.market.MarketDataUnavailable):
        await PORTFOLIO.service.collect_marks(
            [position()], dead_market_client(), request_id=None, cache={}, strict=True
        )
