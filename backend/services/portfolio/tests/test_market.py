"""Tests for the Market Data client: symbol conversion, retry, graceful degradation."""

import asyncio
from decimal import Decimal

import httpx
import pytest

from app.config import Settings
from app.market import MarketDataClient, MarketDataUnavailable, market_symbol
from app.models import Position
from app.service import collect_marks
from tests.conftest import FakeMarket, buy, failing_market, make_client


def run(coro):
    return asyncio.run(coro)


def transport(handler) -> httpx.MockTransport:
    return httpx.MockTransport(handler)


def test_symbol_conversion_drops_the_slash():
    assert market_symbol("BTC/USDT") == "BTCUSDT"
    assert market_symbol("ETH/USDT") == "ETHUSDT"


def test_get_price_reads_the_path_symbol_and_returns_a_decimal():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200,
            json={
                "symbol": "BTC/USDT",
                "price": "97250.5",
                "timestamp": "2026-12-07T10:00:00Z",
                "cached": False,
            },
        )

    client = MarketDataClient("http://market-data:8000", transport=transport(handler))
    price = run(client.get_price("BTC/USDT", request_id="req-1"))

    assert price == Decimal("97250.5")
    assert isinstance(price, Decimal)
    assert seen[0].url.path == "/prices/BTCUSDT"
    assert seen[0].headers["X-Request-ID"] == "req-1"


def test_retrying_transport_errors_then_raise():
    attempts: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        raise httpx.ConnectError("connection refused", request=request)

    client = MarketDataClient("http://market-data:8000", retries=2, transport=transport(handler))
    with pytest.raises(MarketDataUnavailable):
        run(client.get_price("BTC/USDT"))
    assert len(attempts) == 3  # retries=2 -> 3 attempts


def test_a_retry_that_succeeds_wins():
    attempts: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        if len(attempts) == 1:
            raise httpx.ReadTimeout("slow", request=request)
        return httpx.Response(200, json={"symbol": "BTC/USDT", "price": "100"})

    client = MarketDataClient("http://market-data:8000", retries=2, transport=transport(handler))
    assert run(client.get_price("BTC/USDT")) == Decimal("100")
    assert len(attempts) == 2


def test_a_client_error_is_not_retried():
    attempts: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        return httpx.Response(404, json={"detail": "Symbol is not configured"})

    client = MarketDataClient("http://market-data:8000", retries=3, transport=transport(handler))
    with pytest.raises(MarketDataUnavailable):
        run(client.get_price("BTC/USDT"))
    assert len(attempts) == 1


def test_an_unusable_body_raises_market_data_unavailable():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"price": "not-a-number"})

    client = MarketDataClient("http://market-data:8000", transport=transport(handler))
    with pytest.raises(MarketDataUnavailable):
        run(client.get_price("BTC/USDT"))


def test_collect_marks_returns_market_prices_and_caches_them():
    market = FakeMarket(prices={"BTC/USDT": Decimal("98000")})
    positions = [_position("BTC/USDT")]
    cache: dict[str, Decimal] = {}

    marks = run(collect_marks(positions, market, request_id="req-1", cache=cache, strict=False))

    assert marks.prices == {"BTC/USDT": Decimal("98000")}
    assert marks.source == "market_data"
    assert cache == {"BTC/USDT": Decimal("98000")}


def test_collect_marks_falls_back_to_the_last_known_price():
    market = failing_market()
    positions = [_position("BTC/USDT", avg="97000")]
    cache = {"BTC/USDT": Decimal("97500")}

    marks = run(collect_marks(positions, market, request_id=None, cache=cache, strict=False))

    assert marks.source == "fallback"
    assert marks.prices == {"BTC/USDT": Decimal("97500")}  # last known, not the entry price


def test_collect_marks_falls_back_to_the_entry_price_when_nothing_is_cached():
    market = failing_market()
    positions = [_position("BTC/USDT", avg="97250")]

    marks = run(collect_marks(positions, market, request_id=None, cache={}, strict=False))

    assert marks.source == "fallback"
    assert marks.prices == {"BTC/USDT": Decimal("97250")}


def test_collect_marks_propagates_when_strict():
    market = failing_market()
    with pytest.raises(MarketDataUnavailable):
        run(collect_marks([_position("BTC/USDT")], market, request_id=None, cache={}, strict=True))


def test_positions_do_not_call_market_data_when_nothing_is_held(settings: Settings):
    market = FakeMarket(prices={"BTC/USDT": Decimal("98000")})
    with make_client(settings, market=market) as (client, _):
        assert client.get("/positions").json() == []
        assert client.get("/performance").json()["mark_price_source"] == "market_data"

    assert market.calls == []


def test_a_dead_market_data_never_breaks_the_ledger(settings: Settings):
    # Fault isolation (README §4.3): recording a fill needs no market price,
    # and /positions + /performance still answer 200.
    with make_client(settings, market=failing_market()) as (client, _):
        assert client.post("/trades", json=buy()).status_code == 201
        assert client.get("/positions").status_code == 200
        assert client.get("/performance").status_code == 200
        assert client.get("/balance").status_code == 200


def _position(symbol: str, *, avg: str = "97250") -> Position:
    return Position(
        symbol=symbol,
        quantity=Decimal("0.01"),
        avg_entry_price=Decimal(avg),
        realized_pnl=Decimal(0),
    )
