import asyncio

import httpx
import pytest

from app.portfolio import PerformanceSummary, PortfolioClient, PortfolioError


def run(coro):
    return asyncio.run(coro)


def test_get_performance_parses_the_portfolio_payload():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/performance"
        return httpx.Response(200, json={"equity": "10123.45", "win_rate": 62.5})

    client = PortfolioClient("http://portfolio:8000", transport=httpx.MockTransport(handler))
    performance = run(client.get_performance())

    assert performance == PerformanceSummary(equity="10123.45", win_rate=62.5)


def test_server_error_becomes_portfolio_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"detail": "down"})

    client = PortfolioClient("http://portfolio:8000", retries=0, transport=httpx.MockTransport(handler))
    with pytest.raises(PortfolioError, match="unreachable"):
        run(client.get_performance())


def test_client_error_becomes_portfolio_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"detail": "nope"})

    client = PortfolioClient("http://portfolio:8000", transport=httpx.MockTransport(handler))
    with pytest.raises(PortfolioError, match="HTTP 404"):
        run(client.get_performance())
