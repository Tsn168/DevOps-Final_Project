"""Consumer 2 of this service: Notification's real `PerformanceSummary` + templates.

`backend/services/notification/app/portfolio.py` validates GET /performance with
`PerformanceSummary` (equity/realized_pnl/unrealized_pnl as `str | None`,
win_rate as `float | None`), and `app/templates.py::daily_summary_message`
renders it for Telegram. This test runs that real client against a real
Portfolio app over `httpx.ASGITransport` and feeds the real body into the real
formatter, so a type/unit drift between the two services fails here.
"""

import asyncio
import sys
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path

import httpx
import pytest

from app.config import Settings
from app.factory import create_app
from tests.conftest import FakeMarket

SIBLINGS = Path(__file__).resolve().parents[2]

# One winning SELL (+0.10) and one losing SELL (-0.10): win_rate is exactly 50 %.
TRADES = (
    ("n-buy-win", "BUY", "100"),
    ("n-sell-win", "SELL", "110"),
    ("n-buy-loss", "BUY", "100"),
    ("n-sell-loss", "SELL", "90"),
)


@contextmanager
def _sibling_service(name: str):
    """Import from a sibling service that also uses the top-level package `app`."""
    root = SIBLINGS / name
    saved = {n: m for n, m in sys.modules.items() if n == "app" or n.startswith("app.")}
    for module_name in saved:
        del sys.modules[module_name]
    sys.path.insert(0, str(root))
    try:
        yield root
    finally:
        sys.path.remove(str(root))
        for module_name in [n for n in sys.modules if n == "app" or n.startswith("app.")]:
            del sys.modules[module_name]
        sys.modules.update(saved)


def _load_notification():
    if not (SIBLINGS / "notification" / "app" / "templates.py").is_file():
        return None
    with _sibling_service("notification"):
        import importlib

        return importlib.import_module("app.portfolio"), importlib.import_module("app.templates")


NOTIFICATION = _load_notification()
if NOTIFICATION is not None:
    NOTIFICATION_PORTFOLIO, NOTIFICATION_TEMPLATES = NOTIFICATION

needs_notification = pytest.mark.skipif(NOTIFICATION is None, reason="notification service is not present")


async def _seed_and_read_performance(app) -> dict:
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://portfolio") as http:
        for order_id, side, price in TRADES:
            body = {
                "order_id": order_id,
                "symbol": "BTC/USDT",
                "side": side,
                "quantity": "0.01",
                "price": price,
                "fee": "0",
            }
            assert (await http.post("/trades", json=body)).status_code == 201
        return (await http.get("/performance")).json()


@needs_notification
def test_notifications_client_parses_our_real_performance_body(settings: Settings):
    app = create_app(settings, market_client=FakeMarket(prices={"BTC/USDT": Decimal("98000")}))

    async def scenario():
        raw = await _seed_and_read_performance(app)
        client = NOTIFICATION_PORTFOLIO.PortfolioClient(
            "http://portfolio:8000", transport=httpx.ASGITransport(app=app)
        )
        return raw, await client.get_performance()

    raw, summary = asyncio.run(scenario())

    assert summary == NOTIFICATION_PORTFOLIO.PerformanceSummary.model_validate(raw)

    # Money fields must be JSON strings a Decimal accepts, never floats or null.
    for field in ("equity", "realized_pnl", "unrealized_pnl"):
        value = raw[field]
        assert isinstance(value, str), f"{field} was {type(value).__name__}, not a decimal string"
        assert Decimal(value) == Decimal(getattr(summary, field))

    assert isinstance(raw["win_rate"], float)
    assert raw["win_rate"] == 50.0
    assert summary.win_rate == 50.0


@needs_notification
def test_notifications_daily_summary_renders_a_real_body(settings: Settings):
    app = create_app(settings, market_client=FakeMarket(prices={"BTC/USDT": Decimal("98000")}))

    raw = asyncio.run(_seed_and_read_performance(app))
    summary = NOTIFICATION_PORTFOLIO.PerformanceSummary.model_validate(raw)
    message = NOTIFICATION_TEMPLATES.daily_summary_message(summary)

    # win_rate is a percentage (0..100), so the template's `:g` + "%" is correct.
    assert "win rate 50%" in message, message
    assert "win rate 0.5" not in message
    assert "USDT" in message
    # Two round trips at the same entry price: cash is back to 10,000, no
    # position is left open, and one of the two closes made money.
    assert message == (
        "📊 Daily summary — equity 10,000.00 USDT · realized PnL 0.00 · unrealized PnL 0.00 · win rate 50%"
    )


@needs_notification
def test_notifications_summary_of_a_fresh_portfolio(settings: Settings):
    """A brand-new book: win_rate 0.0 and empty money fields still render."""
    app = create_app(settings, market_client=FakeMarket(prices={"BTC/USDT": Decimal("98000")}))

    async def scenario():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://portfolio"
        ) as http:
            return (await http.get("/performance")).json()

    raw = asyncio.run(scenario())
    summary = NOTIFICATION_PORTFOLIO.PerformanceSummary.model_validate(raw)
    message = NOTIFICATION_TEMPLATES.daily_summary_message(summary)

    assert raw["win_rate"] == 0.0
    assert Decimal(raw["equity"]) == Decimal("10000")
    assert message == (
        "📊 Daily summary — equity 10,000.00 USDT · realized PnL 0.00 · unrealized PnL 0.00 · win rate 0%"
    )
