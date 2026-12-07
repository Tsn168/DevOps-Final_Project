"""Integration guarantee: Trading's own PortfolioClient must be able to read us.

README §7: "each service-to-service call is tested by the caller's owner". The
real client lives in `backend/services/trading/app/clients.py`; this test drives
it against our FastAPI app through an `httpx.MockTransport` that routes straight
into `TestClient`, so the exact field access Trading performs (`balance["cash"]`,
`positions[i]["symbol"] / ["quantity"]`, `performance["equity"]`) is exercised
against our real serialisers. If the client cannot be imported (siblings absent),
the same field access is replicated so the guarantee still holds.
"""

import asyncio
import sys
from decimal import Decimal
from pathlib import Path

import httpx
import pytest

from app.config import Settings
from tests.conftest import FakeMarket, buy, make_client, sell

TRADING_ROOT = Path(__file__).resolve().parents[2] / "trading"


def _load_trading_client():
    """Import Trading's PortfolioClient, or None when the sibling service is absent.

    Both services use a package literally named `app`, so the import is done
    with a temporary `sys.modules` swap: Trading's modules are imported, the two
    classes are captured, and the original entries are restored.
    """
    if not (TRADING_ROOT / "app" / "clients.py").is_file():
        return None

    saved = {name: module for name, module in sys.modules.items() if name == "app" or name.startswith("app.")}
    for name in saved:
        del sys.modules[name]
    sys.path.insert(0, str(TRADING_ROOT))
    try:
        import importlib

        clients = importlib.import_module("app.clients")
        models = importlib.import_module("app.domain.models")
        return clients.PortfolioClient, models.OrderResult
    except Exception:  # pragma: no cover - only when Trading is unimportable here
        return None
    finally:
        sys.path.remove(str(TRADING_ROOT))
        for name in [n for n in sys.modules if n == "app" or n.startswith("app.")]:
            del sys.modules[name]
        sys.modules.update(saved)


LOADED = _load_trading_client()
needs_trading = pytest.mark.skipif(LOADED is None, reason="trading service not importable from here")


def _test_client_transport(client) -> httpx.MockTransport:
    """A transport that forwards a real httpx request into the TestClient app."""

    def handler(request: httpx.Request) -> httpx.Response:
        response = client.request(
            request.method,
            request.url.path,
            headers=dict(request.headers),
            content=request.content,
        )
        return httpx.Response(
            response.status_code,
            headers=dict(response.headers),
            content=response.content,
            request=request,
        )

    return httpx.MockTransport(handler)


@pytest.fixture
def trading_client(settings: Settings):
    """Trading's real PortfolioClient pointed at our app, plus the TestClient."""
    market = FakeMarket(prices={"BTC/USDT": Decimal("98000"), "ETH/USDT": Decimal("3400")})
    with make_client(settings, market=market) as (client, _):
        if LOADED is not None:
            PortfolioClient, _OrderResult = LOADED
            http = httpx.AsyncClient(base_url="http://portfolio", transport=_test_client_transport(client))
            yield client, PortfolioClient("portfolio", http, retries=1)
        else:  # pragma: no cover - exercised only without the trading tree
            yield client, None


@needs_trading
def test_get_account_parses_through_tradings_client(trading_client):
    client, portfolio = trading_client
    response = client.post("/trades", json=buy(symbol="BTC/USDT", quantity="0.01", price="97250"))
    assert response.status_code == 201

    snapshot = asyncio.run(portfolio.get_account("BTC/USDT", request_id="req-int"))

    assert snapshot.cash == Decimal("9026.5275")
    assert snapshot.equity == Decimal("10006.5275")  # cash + 0.01 * 98000
    assert snapshot.open_positions == 1
    assert snapshot.position_quantity == Decimal("0.01000000")


@needs_trading
def test_record_trade_parses_through_tradings_client(trading_client):
    client, portfolio = trading_client
    PortfolioClient, OrderResult = LOADED
    order = OrderResult(
        id="ord-int-1",
        symbol="BTC/USDT",
        side="BUY",
        quantity=Decimal("0.01"),
        status="FILLED",
        fill_price=Decimal("97250"),
        fee=Decimal("0.9725"),
        notional=Decimal("972.5"),
        created_at="2026-12-07T10:00:00Z",
    )

    asyncio.run(portfolio.record_trade(order, request_id="req-int"))

    [trade] = client.get("/trades").json()
    assert trade["order_id"] == "ord-int-1"
    assert trade["quantity"] == "0.01000000"
    assert trade["price"] == "97250.00000000"
    assert trade["fee"] == "0.97250000"

    # Replaying the same order through the client must not double-record.
    asyncio.run(portfolio.record_trade(order, request_id="req-int"))
    assert len(client.get("/trades").json()) == 1


@needs_trading
def test_selling_everything_is_visible_to_tradings_account_snapshot(trading_client):
    client, portfolio = trading_client
    client.post("/trades", json=buy(symbol="BTC/USDT", quantity="0.01", price="97250"))
    client.post("/trades", json=sell(symbol="BTC/USDT", quantity="0.01", price="99000"))

    snapshot = asyncio.run(portfolio.get_account("BTC/USDT"))

    assert snapshot.open_positions == 0
    assert snapshot.position_quantity == Decimal(0)


def _replicated_field_access(client) -> tuple[Decimal, int, Decimal, Decimal]:
    """The exact reads in trading/app/clients.py PortfolioClient.get_account."""
    balance = client.get("/balance").json()
    positions = client.get("/positions").json()
    performance = client.get("/performance").json()

    held = {p["symbol"]: Decimal(p["quantity"]) for p in positions}
    cash = Decimal(balance["cash"])
    equity = Decimal(performance["equity"])
    open_positions = sum(1 for qty in held.values() if qty > 0)
    return cash, open_positions, equity, held.get("BTC/USDT", Decimal(0))


def test_tradings_field_access_succeeds_on_our_serialisers(settings: Settings):
    # Runs even without the trading tree: this is the contract Trading relies on.
    with make_client(settings, market=FakeMarket(prices={"BTC/USDT": Decimal("98000")})) as (client, _):
        client.post("/trades", json=buy(symbol="BTC/USDT", quantity="0.01", price="97250"))

        cash, open_positions, equity, held = _replicated_field_access(client)

    assert cash == Decimal("9026.5275")
    assert open_positions == 1
    assert equity == Decimal("10006.5275")
    assert held == Decimal("0.01000000")


def test_notifications_field_access_succeeds_on_our_serialisers(client):
    # backend/services/notification/app/portfolio.py PerformanceSummary parses
    # equity/realized_pnl/unrealized_pnl as str and win_rate as float.
    client.post("/trades", json=buy(quantity="0.01", price="100", fee="0"))
    client.post("/trades", json=sell(quantity="0.01", price="110", fee="0"))

    performance = client.get("/performance").json()

    assert isinstance(performance["equity"], str)
    assert isinstance(performance["realized_pnl"], str)
    assert isinstance(performance["unrealized_pnl"], str)
    assert isinstance(performance["win_rate"], float)
    # Notification renders `f"win rate {win_rate:g}%"`, so it must be a percentage.
    assert performance["win_rate"] == 100.0


@needs_trading
def test_trading_client_sees_a_degraded_but_usable_portfolio(settings: Settings):
    """Market Data down: Trading still gets cash/equity, flagged as a fallback."""
    from tests.conftest import failing_market

    with make_client(settings, market=failing_market()) as (client, _):
        client.post("/trades", json=buy(symbol="BTC/USDT", quantity="0.01", price="97250"))
        PortfolioClient, _ = LOADED
        http = httpx.AsyncClient(base_url="http://portfolio", transport=_test_client_transport(client))
        portfolio = PortfolioClient("portfolio", http, retries=1)

        snapshot = asyncio.run(portfolio.get_account("BTC/USDT"))
        positions = client.get("/positions").json()

    assert snapshot.cash == Decimal("9026.5275")
    # Marked at the entry price: equity is the cash left after paying 972.5 + 0.9725.
    assert snapshot.equity == Decimal("9999.0275")
    assert positions[0]["mark_price_source"] == "fallback"
