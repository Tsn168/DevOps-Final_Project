"""API tests: every endpoint's status code and schema (README §7)."""

import json
import re
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import update

from app.config import Settings
from app.models import Trade
from tests.conftest import FakeMarket, buy, failing_market, make_client, sell


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "portfolio"}


def test_every_response_carries_a_request_id(client):
    response = client.get("/balance", headers={"X-Request-ID": "req-abc"})
    assert response.headers["X-Request-ID"] == "req-abc"

    # No header in: the middleware still generates one.
    assert client.get("/balance").headers["X-Request-ID"]


def test_balance_is_a_single_object_with_cash(client):
    response = client.get("/balance")
    assert response.status_code == 200
    body = response.json()
    assert body["currency"] == "USDT"
    assert body["cash"] == "10000.00000000"
    # RFC 3339 with an explicit UTC offset (SQLite hands back naive datetimes).
    assert datetime.fromisoformat(body["updated_at"]).tzinfo is not None


def test_positions_are_empty_before_any_trade(client):
    response = client.get("/positions")
    assert response.status_code == 200
    assert response.json() == []


def test_positions_are_marked_to_market(settings: Settings):
    market = FakeMarket(prices={"BTC/USDT": Decimal("98000")})
    with make_client(settings, market=market) as (client, _):
        assert client.post("/trades", json=buy()).status_code == 201

        response = client.get("/positions", headers={"X-Request-ID": "req-1"})

    assert response.status_code == 200
    [position] = response.json()
    assert set(position) == {
        "symbol",
        "quantity",
        "avg_entry_price",
        "mark_price",
        "unrealized_pnl",
        "realized_pnl",
        "mark_price_source",
    }
    assert position["symbol"] == "BTC/USDT"
    assert position["quantity"] == "0.01000000"
    assert position["avg_entry_price"] == "97250.00000000"
    assert position["mark_price"] == "98000.00000000"
    # (98000 - 97250) * 0.01 = 7.5
    assert position["unrealized_pnl"] == "7.50000000"
    assert position["mark_price_source"] == "market_data"
    assert market.calls == [("BTC/USDT", "req-1")]


def test_positions_degrade_to_the_entry_price_when_market_data_is_down(settings: Settings):
    with make_client(settings, market=failing_market()) as (client, _):
        assert client.post("/trades", json=buy()).status_code == 201

        response = client.get("/positions")

    assert response.status_code == 200  # fault isolation: no 500
    [position] = response.json()
    assert position["mark_price"] == "97250.00000000"  # average entry price
    assert position["unrealized_pnl"] == "0.00000000"
    assert position["mark_price_source"] == "fallback"


def test_positions_answer_503_when_strict_and_market_data_is_down(tmp_path):
    strict = Settings(
        database_url=f"sqlite:///{tmp_path / 'strict.db'}",
        market_data_strict=True,
    )
    with make_client(strict, market=failing_market()) as (client, _):
        assert client.post("/trades", json=buy()).status_code == 201

        response = client.get("/positions")

    assert response.status_code == 503
    assert response.json()["detail"].startswith("GET /prices/BTCUSDT failed")


def test_recording_a_trade_returns_201_and_the_created_trade(client):
    response = client.post("/trades", json=buy(order_id="ord-7"))
    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"id", "order_id", "symbol", "side", "quantity", "price", "fee", "created_at"}
    assert body["order_id"] == "ord-7"
    assert body["side"] == "BUY"
    assert body["quantity"] == "0.01000000"
    assert body["price"] == "97250.00000000"
    assert body["fee"] == "0.97250000"
    assert isinstance(body["id"], str)


def test_replaying_an_order_id_returns_200_and_does_not_double_record(client):
    first = client.post("/trades", json=buy(order_id="dup"))
    second = client.post("/trades", json=buy(order_id="dup"))

    assert first.status_code == 201
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]
    assert len(client.get("/trades").json()) == 1


def test_selling_more_than_held_is_409(client):
    client.post("/trades", json=buy(quantity="0.01", price="100"))

    response = client.post("/trades", json=sell(quantity="0.02", price="100"))

    assert response.status_code == 409
    assert "only 0.01000000 held" in response.json()["detail"]


def test_invalid_trade_body_is_422(client):
    response = client.post("/trades", json=buy(quantity="-1"))
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)


def test_unknown_symbol_format_is_422(client):
    response = client.post("/trades", json=buy(symbol="BTCUSDT"))
    assert response.status_code == 422


def test_trades_are_newest_first_and_filterable(client):
    client.post("/trades", json=buy(order_id="a", symbol="BTC/USDT", price="100"))
    client.post("/trades", json=buy(order_id="b", symbol="ETH/USDT", price="200"))
    client.post("/trades", json=sell(order_id="c", symbol="BTC/USDT", quantity="0.01", price="110"))

    everything = client.get("/trades").json()
    assert [t["order_id"] for t in everything] == ["c", "b", "a"]

    btc = client.get("/trades", params={"symbol": "BTC/USDT"}).json()
    assert [t["order_id"] for t in btc] == ["c", "a"]

    assert [t["order_id"] for t in client.get("/trades", params={"limit": 1}).json()] == ["c"]


def test_trades_limit_is_validated(client):
    assert client.get("/trades", params={"limit": 0}).status_code == 422
    assert client.get("/trades", params={"limit": 1001}).status_code == 422


def test_performance_schema_and_math(settings: Settings):
    market = FakeMarket(prices={"BTC/USDT": Decimal("98000")})
    with make_client(settings, market=market) as (client, _):
        client.post("/trades", json=buy(quantity="0.01", price="97250", fee="0.9725"))
        client.post("/trades", json=buy(order_id="b", quantity="0.01", price="98000", fee="0"))
        client.post(
            "/trades",
            json=sell(
                order_id="c",
                quantity="0.01",
                price="99000",
                # avg entry 97625 -> (99000 - 97625) * 0.01 - 0.99 = 12.76
                fee="0.99",
            ),
        )

        response = client.get("/performance")

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {
        "equity",
        "realized_pnl",
        "today_realized_pnl",
        "unrealized_pnl",
        "win_rate",
        "starting_balance",
        "trades_count",
        "mark_price_source",
        "updated_at",
    }
    assert body["starting_balance"] == "10000.00000000"
    assert body["trades_count"] == 3
    assert body["realized_pnl"] == "12.76000000"
    # Every fill above was recorded today, so the daily figure equals the lifetime one.
    assert isinstance(body["today_realized_pnl"], str)
    assert re.fullmatch(r"^-?\d+\.\d{8}$", body["today_realized_pnl"])
    assert body["today_realized_pnl"] == body["realized_pnl"] == "12.76000000"
    # Remaining 0.01 still carries the blended entry 97625, marked at 98000.
    assert body["unrealized_pnl"] == "3.75000000"
    # cash 10000 - 972.5 - 0.9725 - 980 + 990 - 0.99 = 9035.5375 ; + 980 = 10015.5375
    assert body["equity"] == "10015.53750000"
    assert body["win_rate"] == 100.0
    assert body["mark_price_source"] == "market_data"


def test_performance_of_a_fresh_portfolio(client):
    body = client.get("/performance").json()
    assert body["equity"] == "10000.00000000"
    assert body["realized_pnl"] == "0.00000000"
    assert body["today_realized_pnl"] == "0.00000000"
    assert body["unrealized_pnl"] == "0.00000000"
    assert body["win_rate"] == 0.0
    assert body["trades_count"] == 0


def test_performance_daily_pnl_excludes_a_fill_from_yesterday(client):
    """Lifetime realised PnL counts the old fill; today's figure must not."""
    client.post("/trades", json=buy(quantity="0.01", price="100", fee="0"))
    client.post("/trades", json=sell(quantity="0.01", price="110", fee="0"))  # +0.10 today

    yesterday = datetime.now(UTC) - timedelta(days=1)
    with client.app.state.session_factory() as session:
        session.execute(update(Trade).where(Trade.order_id == "ord-2").values(created_at=yesterday))
        session.commit()

    body = client.get("/performance").json()

    assert body["realized_pnl"] == "0.10000000"
    assert body["today_realized_pnl"] == "0.00000000"


def test_performance_falls_back_when_market_data_is_down(settings: Settings):
    with make_client(settings, market=failing_market()) as (client, _):
        client.post("/trades", json=buy(quantity="0.01", price="100", fee="0"))

        body = client.get("/performance").json()

    assert body["mark_price_source"] == "fallback"
    # Marked at the entry price, so equity is exactly what was paid.
    assert body["equity"] == "10000.00000000"
    assert body["unrealized_pnl"] == "0.00000000"


def test_reset_restores_the_starting_balance(client):
    client.post("/trades", json=buy())

    response = client.post("/reset")

    assert response.status_code == 200
    assert response.json() == {"status": "reset"}
    assert client.get("/balance").json()["cash"] == "10000.00000000"
    assert client.get("/positions").json() == []
    assert client.get("/trades").json() == []
    assert client.get("/performance").json()["trades_count"] == 0


def test_metrics_exposes_the_equity_gauge(settings: Settings):
    market = FakeMarket(prices={"BTC/USDT": Decimal("98000")})
    with make_client(settings, market=market) as (client, _):
        client.post("/trades", json=buy(quantity="0.01", price="97250", fee="0"))
        client.get("/positions")  # refresh the gauge with the live mark price

        response = client.get("/metrics")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    body = response.text
    assert "atb_portfolio_equity_usd " in body
    equity = _gauge_value(body, "atb_portfolio_equity_usd")
    # cash 10000 - 972.5 = 9027.5 ; + 0.01 * 98000 = 980 -> 10007.5
    assert equity == pytest.approx(10007.5)
    assert "http_request" in body  # prometheus-fastapi-instrumentator is wired too


def _gauge_value(exposition: str, name: str) -> float:
    for line in exposition.splitlines():
        if line.startswith(f"{name} "):
            return float(line.split(" ", 1)[1])
    raise AssertionError(f"{name} not found in:\n{exposition}")


def test_requests_are_logged_as_json(client, caplog):
    with caplog.at_level("INFO", logger="app.request"):
        client.get("/health", headers={"X-Request-ID": "req-log"})

    record = next(r for r in caplog.records if r.getMessage() == "request")
    payload = json.loads(json.dumps({"request_id": record.request_id, "status": record.status}))
    assert payload == {"request_id": "req-log", "status": 200}
