"""Consumer 1 of this service: Trading's real `PortfolioClient`, driven over ASGI.

`backend/services/trading/app/clients.py::PortfolioClient` issues
GET /balance, /positions and /performance concurrently, then reads
`balance["cash"]`, `performance["equity"]` and `positions[i]["symbol"]/["quantity"]`;
`record_trade()` POSTs {order_id, symbol, side, quantity, price, fee} and ignores
the body. Nothing here re-implements that: the real class is imported from the
trading tree (through a temporary `sys.modules` swap, because both trees use a
package named `app`) and pointed at a real Portfolio app via `httpx.ASGITransport`.
"""

import asyncio
import sys
from contextlib import contextmanager
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import httpx
import pytest

from app.config import Settings
from app.factory import create_app
from app.market import MarketDataClient
from tests.conftest import FakeMarket, failing_market

SIBLINGS = Path(__file__).resolve().parents[2]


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


def _load_trading() -> tuple[object, object] | None:
    if not (SIBLINGS / "trading" / "app" / "clients.py").is_file():
        return None
    with _sibling_service("trading"):
        import importlib

        clients = importlib.import_module("app.clients")
        models = importlib.import_module("app.domain.models")
        return clients, models


TRADING = _load_trading()
if TRADING is not None:
    TRADING_CLIENTS, TRADING_MODELS = TRADING

needs_trading = pytest.mark.skipif(TRADING is None, reason="trading service is not present")


def _asgi(app) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://portfolio")


def _order(*, order_id: str, side: str, quantity: str, price: str, fee: str = "0"):
    return TRADING_MODELS.OrderResult(
        id=order_id,
        symbol="BTC/USDT",
        side=side,
        quantity=Decimal(quantity),
        status="FILLED",
        fill_price=Decimal(price),
        fee=Decimal(fee),
        notional=(Decimal(quantity) * Decimal(price)).quantize(Decimal("0.00000001")),
        created_at=datetime(2026, 12, 7, 10, 0, tzinfo=UTC),
    )


@needs_trading
def test_tradings_client_reads_an_empty_portfolio(settings: Settings):
    market = FakeMarket(prices={"BTC/USDT": Decimal("98000")})
    app = create_app(settings, market_client=market)

    async def scenario():
        async with _asgi(app) as http:
            client = TRADING_CLIENTS.PortfolioClient("portfolio", http, retries=1)
            return await client.get_account("BTC/USDT", request_id="req-int")

    snapshot = asyncio.run(scenario())

    assert snapshot.cash == Decimal("10000")
    assert snapshot.equity == Decimal("10000")
    assert snapshot.open_positions == 0
    assert snapshot.position_quantity == Decimal(0)


@needs_trading
def test_tradings_record_trade_then_get_account_sees_the_buy(settings: Settings):
    market = FakeMarket(prices={"BTC/USDT": Decimal("98000")})
    app = create_app(settings, market_client=market)

    async def scenario():
        async with _asgi(app) as http:
            client = TRADING_CLIENTS.PortfolioClient("portfolio", http, retries=1)
            before = await client.get_account("BTC/USDT")
            await client.record_trade(
                _order(order_id="ord-asgi-buy", side="BUY", quantity="0.01", price="97250", fee="0.9725")
            )
            after = await client.get_account("BTC/USDT")
            return before, after

    before, after = asyncio.run(scenario())

    assert before.position_quantity == Decimal(0)
    assert after.position_quantity == Decimal("0.01")
    assert after.open_positions == 1
    # 10000 - (0.01 * 97250 + 0.9725)
    assert after.cash == Decimal("9026.5275")
    # cash + 0.01 * 98000
    assert after.equity == Decimal("10006.5275")


@needs_trading
def test_tradings_get_account_does_not_raise_when_market_data_is_unreachable(settings: Settings):
    market = FakeMarket(prices={"BTC/USDT": Decimal("98000")})
    app = create_app(settings, market_client=market)

    async def scenario():
        async with _asgi(app) as http:
            client = TRADING_CLIENTS.PortfolioClient("portfolio", http, retries=1)
            await client.record_trade(
                _order(order_id="ord-asgi-outage", side="BUY", quantity="0.01", price="97250", fee="0.9725")
            )
            market.error = failing_market().error  # Market Data goes away after the trade
            snapshot = await client.get_account("BTC/USDT", request_id="req-outage")
            positions = (await http.get("/positions")).json()
            return snapshot, positions

    snapshot, positions = asyncio.run(scenario())

    # Degraded, not broken: the mark falls back to the average entry price.
    assert snapshot.cash == Decimal("9026.5275")
    assert snapshot.equity == Decimal("9999.0275")  # 9026.5275 + 0.01 * 97250
    assert snapshot.position_quantity == Decimal("0.01")
    assert positions[0]["mark_price_source"] == "fallback"


@needs_trading
def test_tradings_get_account_survives_our_real_market_data_client_failing(settings: Settings):
    """No fake market: the real MarketDataClient, its retries, and our fallback."""

    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    real_market = MarketDataClient(
        "http://market-data:8000", retries=1, transport=httpx.MockTransport(refuse)
    )
    app = create_app(settings, market_client=real_market)

    async def scenario():
        async with _asgi(app) as http:
            client = TRADING_CLIENTS.PortfolioClient("portfolio", http, retries=1)
            await client.record_trade(
                _order(order_id="ord-real-md", side="BUY", quantity="0.01", price="100")
            )
            return await client.get_account("BTC/USDT")

    snapshot = asyncio.run(scenario())

    # The real client falls back to the average entry price, so equity is the
    # cash left after paying the notional (no fee here).
    assert snapshot.cash == Decimal("9999.00")
    assert snapshot.equity == Decimal("10000.00")  # 9999 + 0.01 * 100
    assert snapshot.position_quantity == Decimal("0.01")
    assert snapshot.equity > 0


def test_both_services_convert_the_symbol_the_same_way():
    """The wire form we request is the one Market Data serves."""
    from app.market import market_symbol as portfolio_symbol

    # Assert the observable contract (the URL we request), not Trading's private helper:
    # it belongs to another team and may be renamed or removed, as upstream did.
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        return httpx.Response(
            200, json={"symbol": "BTC/USDT", "price": "1", "timestamp": "2026-12-07T00:00:00Z"}
        )

    client = MarketDataClient("http://market-data:8000", retries=1, transport=httpx.MockTransport(handler))
    asyncio.run(client.get_price("BTC/USDT"))

    assert seen == ["/prices/BTCUSDT"]
    assert portfolio_symbol("BTC/USDT") == "BTCUSDT"

    if TRADING is None:
        pytest.skip("trading service is not present; the wire-form assertion above still ran")

    trading_symbol = getattr(TRADING_CLIENTS, "market_symbol", None)
    if trading_symbol is None:
        pytest.skip("trading no longer exposes market_symbol(); the wire-form assertion above still ran")

    assert portfolio_symbol("BTC/USDT") == trading_symbol("BTC/USDT")


def test_ops_endpoints_are_served_at_the_service_root(settings: Settings):
    """docker-compose and Prometheus scrape /health and /metrics without a prefix."""
    app = create_app(settings, market_client=FakeMarket(prices={"BTC/USDT": Decimal("98000")}))

    async def scenario():
        async with _asgi(app) as http:
            return await http.get("/health"), await http.get("/metrics")

    health, metrics = asyncio.run(scenario())

    assert health.status_code == 200
    assert health.json() == {"status": "ok", "service": "portfolio"}
    assert metrics.status_code == 200
    assert "atb_portfolio_equity_usd" in metrics.text
