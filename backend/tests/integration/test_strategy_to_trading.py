"""Strategy -> Trading (caller's owner: Somnang, README §7).

A BUY signal must become a real order in Trading, priced from Market Data and
risk-checked against Portfolio. Assertions cover the order contract and the
signal_id trace that ties the two services together.
"""

from __future__ import annotations

import httpx

FAKE_PRICE = 110.0
TRADE_QUANTITY = 0.01


def test_strategy_run_places_an_order_in_trading(strategy: str, trading: str) -> None:
    response = httpx.post(f"{strategy}/strategies/sma-btc/run", timeout=30)
    assert response.status_code == 200, response.text
    signal = response.json()
    assert signal["signal"] == "BUY"

    orders = httpx.get(f"{trading}/orders", params={"limit": 50}, timeout=10).json()
    matching = [order for order in orders if order["signal_id"] == signal["id"]]
    assert len(matching) == 1, f"expected one order for signal {signal['id']}, got {orders}"

    order = matching[0]
    assert order["symbol"] == "BTC/USDT"
    assert order["side"] == "BUY"
    assert order["status"] == "FILLED"
    assert float(order["quantity"]) == TRADE_QUANTITY
    assert float(order["fill_price"]) > 0
    # The order was priced from Market Data, not from a hard-coded value.
    assert abs(float(order["fill_price"]) - FAKE_PRICE) <= FAKE_PRICE * 0.01
    assert order["stop_loss_price"] is not None


def test_the_fill_reaches_portfolio(strategy: str, portfolio: str) -> None:
    httpx.post(f"{strategy}/strategies/sma-btc/run", timeout=30)

    positions = httpx.get(f"{portfolio}/positions", timeout=10).json()
    btc = next((p for p in positions if p["symbol"] == "BTC/USDT"), None)
    assert btc is not None, f"no BTC/USDT position after a filled BUY: {positions}"
    assert float(btc["quantity"]) > 0
    assert float(btc["mark_price"]) == FAKE_PRICE

    performance = httpx.get(f"{portfolio}/performance", timeout=10).json()
    assert float(performance["starting_balance"]) == 10_000
    assert float(performance["equity"]) > 0


def test_trading_rejects_a_sell_without_a_position(trading: str) -> None:
    response = httpx.post(
        f"{trading}/orders",
        json={"symbol": "ETH/USDT", "side": "SELL", "quantity": "1", "signal_id": "manual-test"},
        timeout=30,
    )
    # Risk rejections are not HTTP errors: 201 Created with status REJECTED.
    assert response.status_code == 201, response.text
    order = response.json()
    assert order["status"] == "REJECTED"
    assert order["reject_reason"] == "INSUFFICIENT_POSITION"
