"""Fake Market Data + Portfolio behind httpx.MockTransport, so the real HTTP
clients (retries, parsing) are exercised without any other service running."""

from dataclasses import dataclass, field
from decimal import Decimal

import httpx
import pytest
from fastapi.testclient import TestClient

from app.clients import MarketDataClient, PortfolioClient
from app.domain.broker import PaperBroker
from app.domain.events import OrderEvent
from app.main import create_app
from app.service import TradingService


@dataclass
class FakeUpstream:
    price: str = "100"
    cash: str = "10000"
    equity: str = "10000"
    positions: list[dict] = field(default_factory=list)
    # path -> list of status codes to answer before behaving normally, e.g. {"/balance": [503, 503]}
    failures: dict[str, list[int]] = field(default_factory=dict)
    down: set[str] = field(default_factory=set)  # paths that raise a connection error every time
    trades: list[dict] = field(default_factory=list)
    calls: list[httpx.Request] = field(default_factory=list)

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        path = request.url.path
        if path in self.down:
            raise httpx.ConnectError("connection refused", request=request)
        if self.failures.get(path):
            return httpx.Response(self.failures[path].pop(0))
        if path.startswith("/prices/"):
            return httpx.Response(200, json={"symbol": path.removeprefix("/prices/"), "price": self.price})
        if path == "/balance":
            return httpx.Response(200, json={"cash": self.cash})
        if path == "/positions":
            return httpx.Response(200, json=self.positions)
        if path == "/performance":
            return httpx.Response(200, json={"equity": self.equity})
        if path == "/trades" and request.method == "POST":
            self.trades.append(httpx.Response(200, content=request.content).json())
            return httpx.Response(201, json={})
        return httpx.Response(404)


class RecordingPublisher:
    def __init__(self) -> None:
        self.events: list[OrderEvent] = []

    async def publish(self, event: OrderEvent) -> None:
        self.events.append(event)


@pytest.fixture
def upstream() -> FakeUpstream:
    return FakeUpstream()


@pytest.fixture
def publisher() -> RecordingPublisher:
    return RecordingPublisher()


@pytest.fixture
def service(upstream: FakeUpstream, publisher: RecordingPublisher) -> TradingService:
    transport = httpx.MockTransport(upstream.handle)
    return TradingService(
        market=MarketDataClient(
            "market-data", httpx.AsyncClient(transport=transport, base_url="http://md"), 3, retry_wait_s=0
        ),
        portfolio=PortfolioClient(
            "portfolio", httpx.AsyncClient(transport=transport, base_url="http://pf"), 3, retry_wait_s=0
        ),
        broker=PaperBroker(fee_pct=Decimal(0), slippage_pct=Decimal(0)),
        publisher=publisher,
    )


@pytest.fixture
def client(service: TradingService):
    with TestClient(create_app(service)) as c:
        yield c
