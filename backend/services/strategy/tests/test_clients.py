import asyncio
import json

import httpx
import pytest

from app.clients import HttpJsonClient, MarketDataClient, TradingClient, UpstreamError
from tests.conftest import BUY_CANDLES


def mock_transport(handler) -> httpx.MockTransport:
    return httpx.MockTransport(handler)


def run(coro):
    return asyncio.run(coro)


def test_request_parses_json_and_forwards_request_id():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"ok": True})

    client = HttpJsonClient("http://market:8000", transport=mock_transport(handler))
    result = run(client.request("GET", "/x", params={"limit": 5}, request_id="req-123"))

    assert result == {"ok": True}
    assert str(seen[0].url) == "http://market:8000/x?limit=5"
    assert seen[0].headers["X-Request-ID"] == "req-123"


def test_server_errors_are_retried_then_raise():
    attempts: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        return httpx.Response(503, json={"detail": "down"})

    client = HttpJsonClient("http://market:8000", retries=1, transport=mock_transport(handler))
    with pytest.raises(UpstreamError):
        run(client.request("GET", "/x"))
    assert len(attempts) == 2


def test_client_errors_are_not_retried():
    attempts: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        return httpx.Response(404, json={"detail": "nope"})

    client = HttpJsonClient("http://market:8000", retries=2, transport=mock_transport(handler))
    with pytest.raises(UpstreamError, match="HTTP 404"):
        run(client.request("GET", "/x"))
    assert len(attempts) == 1


def test_connection_errors_become_upstream_errors():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    client = HttpJsonClient("http://market:8000", retries=0, transport=mock_transport(handler))
    with pytest.raises(UpstreamError, match="failed"):
        run(client.request("GET", "/x"))


def test_market_client_quotes_symbol_and_parses_candles():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=[c.model_dump(mode="json") for c in BUY_CANDLES])

    client = MarketDataClient("http://market:8000", transport=mock_transport(handler))
    candles = run(client.get_candles("BTC/USDT", interval="1m", limit=30, request_id="req-9"))

    assert len(candles) == len(BUY_CANDLES)
    assert candles[-1].close == BUY_CANDLES[-1].close
    assert str(seen[0].url).startswith("http://market:8000/candles/BTC%2FUSDT?")
    assert seen[0].url.params["interval"] == "1m"
    assert seen[0].url.params["limit"] == "30"


def test_market_client_rejects_malformed_candles():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=[{"close": "not-a-number"}])

    client = MarketDataClient("http://market:8000", transport=mock_transport(handler))
    with pytest.raises(UpstreamError, match="invalid candles"):
        run(client.get_candles("BTC/USDT", interval="1m", limit=30))


def test_market_client_rejects_a_non_list_payload():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"detail": "oops"})

    client = MarketDataClient("http://market:8000", transport=mock_transport(handler))
    with pytest.raises(UpstreamError):
        run(client.get_candles("BTC/USDT", interval="1m", limit=30))


def test_trading_client_posts_the_order():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"id": "ord-1", "status": "FILLED"})

    client = TradingClient("http://trading:8000", transport=mock_transport(handler))
    order = {"symbol": "BTC/USDT", "side": "BUY", "quantity": "0.01", "signal_id": "sig-1"}
    result = run(client.place_order(order, request_id="req-1"))

    assert result["status"] == "FILLED"
    assert seen[0].method == "POST"
    assert json.loads(seen[0].content) == order
