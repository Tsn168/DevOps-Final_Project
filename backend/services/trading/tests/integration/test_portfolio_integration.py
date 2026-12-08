"""Integration test Trading -> Portfolio (README §7: tested by the caller's owner).

Runs the real Trading app against a real, running Portfolio Service over HTTP;
only Market Data is faked (fixed price), so the numbers are predictable.
Skipped unless TRADING_IT_PORTFOLIO_URL points at a Portfolio Service, e.g.:

    cd backend/services/portfolio && uvicorn app.main:app --port 8004
    TRADING_IT_PORTFOLIO_URL=http://localhost:8004 pytest tests/integration

The test resets the Portfolio before each case, so never point it at a portfolio you care about.
"""

import os
from decimal import Decimal

import httpx
import pytest
from fastapi.testclient import TestClient

from app.clients import MarketDataClient
from app.config import Settings
from app.factory import create_app

PORTFOLIO_URL = os.getenv("TRADING_IT_PORTFOLIO_URL")
pytestmark = pytest.mark.skipif(
    not PORTFOLIO_URL, reason="set TRADING_IT_PORTFOLIO_URL to a running Portfolio Service"
)

PRICE = "100"
BUY = {"symbol": "BTC/USDT", "side": "BUY", "quantity": "1", "signal_id": "it-sig"}


@pytest.fixture
def portfolio():
    with httpx.Client(base_url=PORTFOLIO_URL, timeout=15) as http:
        http.post("/reset").raise_for_status()
        yield http


@pytest.fixture
def trading(portfolio):
    market = MarketDataClient(
        "market-data",
        httpx.AsyncClient(
            transport=httpx.MockTransport(lambda request: httpx.Response(200, json={"price": PRICE})),
            base_url="http://market",
        ),
        retries=1,
    )
    # Real PortfolioClient built from settings; default PaperBroker (0.1 % fee, 0.05 % slippage).
    app = create_app(Settings(database_url="sqlite://", portfolio_url=PORTFOLIO_URL), market=market)
    with TestClient(app) as client:
        yield client


def held(portfolio, symbol: str = "BTC/USDT") -> Decimal:
    return sum(
        (Decimal(p["quantity"]) for p in portfolio.get("/positions").json() if p["symbol"] == symbol),
        Decimal(0),
    )


def test_filled_buy_is_recorded_in_portfolio(trading, portfolio):
    order = trading.post("/orders", json=BUY).json()

    assert order["status"] == "FILLED", order
    trades = portfolio.get("/trades").json()
    assert [t["order_id"] for t in trades] == [order["id"]]
    assert Decimal(trades[0]["price"]) == Decimal(order["fill_price"])
    assert Decimal(trades[0]["fee"]) == Decimal(order["fee"])
    cost = Decimal(order["notional"]) + Decimal(order["fee"])
    assert Decimal(portfolio.get("/balance").json()["cash"]) == Decimal(10_000) - cost
    assert held(portfolio) == Decimal(1)


def test_sell_more_than_held_is_rejected_using_portfolio_positions(trading, portfolio):
    trading.post("/orders", json=BUY)

    order = trading.post("/orders", json={**BUY, "side": "SELL", "quantity": "2"}).json()

    assert order["reject_reason"] == "INSUFFICIENT_POSITION"
    assert len(portfolio.get("/trades").json()) == 1  # nothing recorded for the rejection


def test_round_trip_closes_the_position(trading, portfolio):
    trading.post("/orders", json=BUY)

    sell = trading.post("/orders", json={**BUY, "side": "SELL"}).json()

    assert sell["status"] == "FILLED", sell
    assert held(portfolio) == 0
    assert len(portfolio.get("/trades").json()) == 2


def test_position_limit_uses_portfolio_equity(trading, portfolio):
    # 11 BTC at ~100 = ~1,100 USDT, over 10 % of the 10,000 starting equity
    order = trading.post("/orders", json={**BUY, "quantity": "11"}).json()

    assert order["reject_reason"] == "MAX_POSITION_EXCEEDED"
    assert portfolio.get("/trades").json() == []
