"""Regression tests for defects found by an adversarial audit of the ledger.

Every test in this file failed against the implementation as it stood before the
audit; they lock the corresponding fix in.
"""

import asyncio
import tempfile
from decimal import Decimal

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import repository
from app.config import Settings
from app.db import make_session_factory
from app.factory import create_app
from app.market import MarketDataClient, MarketDataUnavailable
from app.models import Account, Position, Trade
from app.schemas import TradeRequest
from tests.conftest import FakeMarket, buy, failing_market, make_client

START = Decimal("10000")


def settings_for(tmp) -> Settings:
    return Settings(
        database_url=f"sqlite:///{tmp}/regression.db",
        starting_balance=START,
        market_data_url="http://unused",
    )


# --------------------------------------------------------------------------- #
# 1. Ledger arithmetic must never escape as decimal.InvalidOperation -> 500.
# --------------------------------------------------------------------------- #


def test_unrepresentable_notional_is_rejected_with_422_not_500():
    # quantity * price = 999999999999 ** 2 ≈ 1e24, which does not fit
    # Numeric(24, 8) nor even the default Decimal context. The request fields
    # each pass `max_digits=20`, so validation alone cannot catch it.
    with tempfile.TemporaryDirectory() as tmp, make_client(settings_for(tmp)) as (client, _):
        response = client.post(
            "/trades",
            json=buy(order_id="huge", quantity="999999999999", price="999999999999", fee="0"),
        )

    assert response.status_code == 422, response.text
    assert isinstance(response.json()["detail"], list)
    # A field-level validation error, not a ledger exception.
    assert response.json()["detail"][0]["loc"] == ["body"]


def test_a_fill_that_cannot_be_stored_is_rejected_and_leaves_the_book_alone():
    # Cash is allowed to go negative (risk rules live in Trading), but it must
    # stay representable in Numeric(24, 8) = 16 integer digits. Two 9e15
    # notionals take it to -1.8e16, which is not. The second fill must be
    # refused *before* anything is written, and a second request must not
    # double-apply the first.
    with tempfile.TemporaryDirectory() as tmp, make_client(settings_for(tmp)) as (client, _):
        first = client.post(
            "/trades", json=buy(order_id="n1", quantity="90000000", price="100000000", fee="0")
        )
        second = client.post(
            "/trades", json=buy(order_id="n2", quantity="90000000", price="100000000", fee="0")
        )
        balance = client.get("/balance").json()
        positions = client.get("/positions").json()
        ledger = client.get("/trades").json()

    assert first.status_code == 201
    assert second.status_code == 409
    # The rejected fill left no trace: cash is unchanged and still representable.
    assert Decimal(balance["cash"]) == Decimal("-8999999999990000.00000000")
    assert positions[0]["quantity"] == "90000000.00000000"
    assert [t["order_id"] for t in ledger] == ["n1"]


# --------------------------------------------------------------------------- #
# 2. Mark prices come from an external service; validate them at the boundary.
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("raw", ["NaN", "Infinity", "-Infinity", "-1", "0", "1e300"])
def test_unusable_market_prices_are_rejected(raw):
    def handler(request):
        return httpx.Response(200, json={"symbol": "BTC/USDT", "price": raw})

    client = MarketDataClient("http://market", transport=httpx.MockTransport(handler))
    with pytest.raises(MarketDataUnavailable):
        asyncio.run(client.get_price("BTC/USDT"))


def test_malformed_market_response_degrades_instead_of_500():
    def handler(request):
        return httpx.Response(200, text="<html>gateway</html>", headers={"content-type": "text/html"})

    client = MarketDataClient("http://market", transport=httpx.MockTransport(handler))
    with pytest.raises(MarketDataUnavailable):
        asyncio.run(client.get_price("BTC/USDT"))


def test_absurd_mark_price_degrades_instead_of_500():
    # A 1e300 mark used to blow up q8() and 500 /positions, /performance and
    # even /metrics. With validation it is treated as unavailable.
    class Absurd(FakeMarket):
        async def get_price(self, symbol, request_id=None):
            raise MarketDataUnavailable("price out of range")

    app = create_app(settings_for(tempfile.mkdtemp()), market_client=Absurd())
    with TestClient(app, raise_server_exceptions=False) as client:
        client.post("/trades", json=buy(quantity="1", price="100", fee="0"))
        responses = {path: client.get(path) for path in ("/positions", "/performance", "/metrics")}

    assert responses["/positions"].status_code == 200
    assert responses["/performance"].status_code == 200
    assert responses["/metrics"].status_code == 200
    assert responses["/positions"].json()[0]["mark_price_source"] == "fallback"


# --------------------------------------------------------------------------- #
# 3. Fallback must not manufacture, cache or report a stale price.
# --------------------------------------------------------------------------- #


def test_fallback_does_not_poison_the_shared_price_cache():
    # Market Data is down. The first /positions falls back to the entry price
    # (100) and used to cache that fabricated number. A later BUY moves the real
    # average entry to 150, but the stale cached 100 kept producing a bogus
    # unrealized PnL of -100 while the response said "fallback".
    with make_client(settings_for(tempfile.mkdtemp()), market=failing_market()) as (client, _):
        client.post("/trades", json=buy(order_id="a", quantity="1", price="100", fee="0"))
        first = client.get("/positions").json()[0]

        client.post("/trades", json=buy(order_id="b", quantity="1", price="200", fee="0"))
        second = client.get("/positions").json()[0]

    assert first["unrealized_pnl"] == "0.00000000"
    # Documented guarantee: fallback marks at the average entry, so PnL is 0.
    assert second["avg_entry_price"] == "150.00000000"
    assert second["mark_price"] == "150.00000000"
    assert second["unrealized_pnl"] == "0.00000000"
    assert second["mark_price_source"] == "fallback"


def test_positions_label_mark_price_source_per_symbol():
    # BTC is live, ETH is down. Labelling both "fallback" (the old behaviour)
    # misreports a live mark price, and vice versa.
    class Mixed(FakeMarket):
        async def get_price(self, symbol, request_id=None):
            if symbol == "ETH/USDT":
                raise MarketDataUnavailable("eth down")
            return Decimal("100")

    with make_client(settings_for(tempfile.mkdtemp()), market=Mixed()) as (client, _):
        client.post("/trades", json=buy(order_id="a", symbol="BTC/USDT", quantity="1", price="90", fee="0"))
        client.post("/trades", json=buy(order_id="b", symbol="ETH/USDT", quantity="1", price="50", fee="0"))
        positions = {p["symbol"]: p for p in client.get("/positions").json()}
        performance = client.get("/performance").json()

    assert positions["BTC/USDT"]["mark_price_source"] == "market_data"
    assert positions["ETH/USDT"]["mark_price_source"] == "fallback"
    # The aggregate flag stays "fallback" because at least one mark degraded.
    assert performance["mark_price_source"] == "fallback"


# --------------------------------------------------------------------------- #
# 4. One economic quantity must serialise to one number on every endpoint.
# --------------------------------------------------------------------------- #


def test_positions_and_performance_agree_on_unrealized_pnl():
    # 0.25 * (0.0000002 - 0.0000001) = 2.5e-8. /positions formatted the raw
    # Decimal with the default ROUND_HALF_EVEN (2e-8), while /performance ran it
    # through q8 (ROUND_HALF_UP, 3e-8).
    class TwoE8(FakeMarket):
        async def get_price(self, symbol, request_id=None):
            return Decimal("0.0000002")

    with make_client(settings_for(tempfile.mkdtemp()), market=TwoE8()) as (client, _):
        client.post("/trades", json=buy(order_id="a", quantity="0.25", price="0.0000001", fee="0"))
        position = client.get("/positions").json()[0]
        performance = client.get("/performance").json()

    assert position["unrealized_pnl"] == performance["unrealized_pnl"] == "0.00000003"


# --------------------------------------------------------------------------- #
# 5. Errors must still be traceable: X-Request-ID on a 500 as well.
# --------------------------------------------------------------------------- #


def test_a_500_response_still_carries_the_request_id():
    with tempfile.TemporaryDirectory() as tmp:
        app = create_app(settings_for(tmp), market_client=FakeMarket())

        @app.get("/boom")
        def boom() -> None:
            raise RuntimeError("deliberate")

        with TestClient(app, raise_server_exceptions=False) as client:
            response = client.get("/boom", headers={"X-Request-ID": "req-500"})

    assert response.status_code == 500
    assert response.headers.get("X-Request-ID") == "req-500"
    # The client must not receive the internal exception text.
    assert "deliberate" not in response.text


# --------------------------------------------------------------------------- #
# 6. Idempotency must survive the check-then-insert race.
# --------------------------------------------------------------------------- #


def test_order_id_race_recovers_instead_of_500(session: Session, monkeypatch):
    # Two replicas pass the "does this order_id exist?" check at the same time.
    # The loser hits the UNIQUE index on commit; it must return the winner's
    # trade (200) rather than a 500.
    body = TradeRequest.model_validate(
        {
            "order_id": "race",
            "symbol": "BTC/USDT",
            "side": "BUY",
            "quantity": "1",
            "price": "100",
            "fee": "0",
        }
    )
    factory = make_session_factory(session.get_bind())
    with factory() as winner:
        assert repository.record_trade(winner, body, START).created is True

    # Simulate the loser's pre-check having run before the winner committed:
    # miss once, then behave normally so the post-IntegrityError recovery works.
    real_lookup = repository.get_trade_by_order_id
    calls = {"n": 0}

    def miss_once(sess, order_id):
        calls["n"] += 1
        if calls["n"] == 1:
            return None
        return real_lookup(sess, order_id)

    monkeypatch.setattr(repository, "get_trade_by_order_id", miss_once)

    recorded = repository.record_trade(session, body, START)

    assert recorded.created is False
    assert recorded.trade.order_id == "race"
    assert repository.count_trades(session) == 1
    assert repository.ensure_account(session, START).cash == Decimal("9900.00000000")


# --------------------------------------------------------------------------- #
# 7. Two concurrent fills must not both pass the holdings check (write skew).
# --------------------------------------------------------------------------- #


def test_concurrent_sells_of_the_same_unit_cannot_oversell(tmp_path):
    # Both handlers read quantity=1, both pass "do I hold enough?", both are
    # recorded and cash is credited twice. On PostgreSQL the account row lock
    # prevents it; on SQLite (which ignores FOR UPDATE) the engine takes the
    # write lock at BEGIN IMMEDIATE.
    import threading

    from app.db import Base, make_engine, make_session_factory

    engine = make_engine(f"sqlite:///{tmp_path / 'skew.db'}")
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)
    with factory() as seeded:
        repository.record_trade(
            seeded,
            TradeRequest.model_validate(
                {
                    "order_id": "seed",
                    "symbol": "BTC/USDT",
                    "side": "BUY",
                    "quantity": "1",
                    "price": "100",
                    "fee": "0",
                }
            ),
            START,
        )

    results: dict[str, str] = {}
    barrier = threading.Barrier(2)

    def sell(order_id: str) -> None:
        with factory() as worker:
            body = TradeRequest.model_validate(
                {
                    "order_id": order_id,
                    "symbol": "BTC/USDT",
                    "side": "SELL",
                    "quantity": "1",
                    "price": "100",
                    "fee": "0",
                }
            )
            barrier.wait(timeout=10)  # both are inside the handler now
            try:
                recorded = repository.record_trade(worker, body, START)
                results[order_id] = "created" if recorded.created else "replay"
            except repository.SellExceedsHoldings:
                results[order_id] = "rejected"
            except Exception as exc:  # noqa: BLE001
                results[order_id] = f"{type(exc).__name__}: {exc}"

    threads = [threading.Thread(target=sell, args=(oid,)) for oid in ("sell-a", "sell-b")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    with factory() as check:
        sells = check.scalar(select(func.count()).select_from(Trade).where(Trade.side == "SELL"))
        held = check.get(Position, "BTC/USDT")
        cash = check.get(Account, 1).cash
    engine.dispose()

    assert sorted(results.values()) == ["created", "rejected"], results
    assert sells == 1
    assert held.quantity == Decimal("0.00000000")
    # 10,000 - 100 (the BUY) + 100 (the single SELL) = 10,000; a double credit
    # would leave 10,100.
    assert cash == Decimal("10000.00000000")
