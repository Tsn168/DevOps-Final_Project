"""Test fixtures: isolated SQLite DB, fake Telegram sender and Portfolio client."""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.factory import create_app
from app.portfolio import PerformanceSummary
from app.telegram import TelegramError


def order_event(
    event_type: str = "order.filled",
    *,
    event_id: str | None = None,
    request_id: str | None = "req-1",
    **order_overrides: Any,
) -> dict[str, Any]:
    order = {
        "id": "ord-1",
        "symbol": "BTC/USDT",
        "side": "BUY",
        "quantity": "0.01000000",
        "status": "FILLED" if event_type == "order.filled" else "REJECTED",
        "fill_price": "97250.00000000",
        "fee": "0.97250000",
        "notional": "972.50000000",
        "stop_loss_price": "92387.50000000",
        "reject_reason": None,
        "reject_detail": None,
        "signal_id": "sig-42",
        "created_at": "2026-12-01T10:00:00Z",
    }
    order.update(order_overrides)
    return {
        "event_id": event_id or str(uuid.uuid4()),
        "event_type": event_type,
        "version": 1,
        "occurred_at": "2026-12-01T10:00:00Z",
        "source": "trading",
        "request_id": request_id,
        "order": order,
    }


def signal_event(*, event_id: str | None = None, signal: str = "BUY") -> dict[str, Any]:
    return {
        "event_id": event_id or str(uuid.uuid4()),
        "event_type": "strategy.signal",
        "version": 1,
        "occurred_at": "2026-12-01T10:00:00Z",
        "source": "strategy",
        "request_id": "req-2",
        "signal": {
            "id": "sig-1",
            "strategy_id": "sma-btc",
            "symbol": "BTC/USDT",
            "signal": signal,
            "price": "97250.12345678",
            "indicators": {"sma_fast": "97200"},
        },
    }


@dataclass
class FakeTelegram:
    sent: list[tuple[str, str]] = field(default_factory=list)
    fail: bool = False

    async def send(self, chat_id: str, text: str) -> None:
        if self.fail:
            raise TelegramError("telegram down")
        self.sent.append((chat_id, text))


@dataclass
class FakePortfolio:
    performance: PerformanceSummary = field(
        default_factory=lambda: PerformanceSummary(
            equity="10123.45",
            realized_pnl="12.34",
            unrealized_pnl="5.67",
            win_rate=62.5,
        )
    )
    error: Exception | None = None

    async def get_performance(self) -> PerformanceSummary:
        if self.error is not None:
            raise self.error
        return self.performance


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(
        database_url=f"sqlite:///{tmp_path / 'notification.db'}",
        start_consumer=False,
        daily_summary_enabled=False,
        rabbitmq_url="",
    )


@contextmanager
def make_client(
    settings: Settings,
    *,
    telegram: FakeTelegram | None = None,
    portfolio: FakePortfolio | None = None,
) -> Iterator[tuple[TestClient, FakeTelegram, FakePortfolio]]:
    fake_telegram = telegram or FakeTelegram()
    fake_portfolio = portfolio or FakePortfolio()
    app = create_app(settings, telegram_sender=fake_telegram, portfolio_client=fake_portfolio)
    with TestClient(app) as client:
        yield client, fake_telegram, fake_portfolio


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with make_client(settings) as (test_client, _, _):
        yield test_client


__all__ = [
    "FakePortfolio",
    "FakeTelegram",
    "make_client",
    "order_event",
    "signal_event",
]
