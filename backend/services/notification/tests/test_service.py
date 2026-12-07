import asyncio

import pytest

from app.config import Settings
from app.portfolio import PortfolioError
from app.repository import get_or_create_settings
from app.schemas import IncomingEvent, PipelineResult
from app.service import (
    ChatNotConfiguredError,
    DeliveryFailedError,
    handle_event,
    send_daily_summary,
    send_pipeline,
    send_test,
)
from tests.conftest import FakePortfolio, FakeTelegram, make_client, order_event, signal_event

CHAT = "-1001234567890"


def run(coro):
    return asyncio.run(coro)


def configure(client, **overrides):
    body = {
        "events": ["order.filled", "order.rejected", "strategy.signal"],
        "telegram_chat_id": CHAT,
        "muted": False,
    }
    body.update(overrides)
    response = client.put("/settings", json=body)
    assert response.status_code == 200


def handle(client, telegram, event: dict):
    with client.app.state.session_factory() as session:
        settings = get_or_create_settings(session)
        return run(
            handle_event(
                session,
                IncomingEvent.model_validate(event),
                settings=settings,
                telegram=telegram,
            )
        )


def test_subscribed_event_is_sent_and_recorded(settings: Settings):
    with make_client(settings) as (client, telegram, _):
        configure(client)
        notification = handle(client, telegram, order_event())

        assert notification is not None
        assert notification.status == "SENT"
        assert telegram.sent == [(CHAT, "🟢 BUY 0.01 BTC/USDT @ 97,250.00 (fee 0.97)")]


def test_duplicate_event_is_dropped(settings: Settings):
    with make_client(settings) as (client, telegram, _):
        configure(client)
        event = order_event(event_id="5b0e7c1e-3f7a-4a7e-9a55-0b5c3f1f9d21")

        assert handle(client, telegram, event) is not None
        assert handle(client, telegram, event) is None
        assert len(telegram.sent) == 1


def test_muted_service_sends_nothing(settings: Settings):
    with make_client(settings) as (client, telegram, _):
        configure(client, muted=True)
        assert handle(client, telegram, order_event()) is None
        assert telegram.sent == []


def test_event_not_subscribed_is_skipped(settings: Settings):
    with make_client(settings) as (client, telegram, _):
        configure(client, events=["order.rejected"])
        assert handle(client, telegram, order_event()) is None
        assert telegram.sent == []


def test_without_chat_id_nothing_is_sent(settings: Settings):
    with make_client(settings) as (client, telegram, _):
        # Defaults: no chat ID configured.
        assert handle(client, telegram, order_event()) is None
        assert telegram.sent == []


def test_strategy_signal_event_is_sent(settings: Settings):
    with make_client(settings) as (client, telegram, _):
        configure(client)
        notification = handle(client, telegram, signal_event())
        assert notification.event == "strategy.signal"
        assert telegram.sent[0][1] == "📈 BTC/USDT BUY @ 97,250.12"


def test_delivery_failure_is_recorded_as_failed(settings: Settings):
    with make_client(settings, telegram=FakeTelegram(fail=True)) as (client, telegram, _):
        configure(client)
        notification = handle(client, telegram, order_event())
        assert notification.status == "FAILED"


def test_send_test_requires_a_chat_id(settings: Settings):
    with make_client(settings) as (client, telegram, _), client.app.state.session_factory() as session:
        settings_row = get_or_create_settings(session)
        with pytest.raises(ChatNotConfiguredError):
            run(send_test(session, settings=settings_row, telegram=telegram))


def test_send_test_raises_after_recording_a_failure(settings: Settings):
    with make_client(settings, telegram=FakeTelegram(fail=True)) as (client, telegram, _):
        configure(client)
        with client.app.state.session_factory() as session:
            settings_row = get_or_create_settings(session)
            with pytest.raises(DeliveryFailedError) as excinfo:
                run(send_test(session, settings=settings_row, telegram=telegram))
            assert excinfo.value.notification.status == "FAILED"


def test_pipeline_is_sent_even_when_muted_and_unsubscribed(settings: Settings):
    with make_client(settings) as (client, telegram, _):
        configure(client, events=[], muted=True)
        result = PipelineResult(job="atb", build="7", status="success")
        with client.app.state.session_factory() as session:
            settings_row = get_or_create_settings(session)
            notification = run(send_pipeline(session, result, settings=settings_row, telegram=telegram))
        assert notification.event == "pipeline"
        assert telegram.sent[0][1] == "✅ Pipeline atb #7 success"


def test_daily_summary_sends_portfolio_performance(settings: Settings):
    with make_client(settings) as (client, telegram, _):
        configure(client)
        with client.app.state.session_factory() as session:
            settings_row = get_or_create_settings(session)
            notification = run(
                send_daily_summary(
                    session,
                    settings=settings_row,
                    portfolio=FakePortfolio(),
                    telegram=telegram,
                )
            )
        assert notification.event == "daily.summary"
        assert "equity 10,123.45 USDT" in telegram.sent[0][1]


def test_daily_summary_skips_when_muted(settings: Settings):
    with make_client(settings) as (client, telegram, _):
        configure(client, muted=True)
        with client.app.state.session_factory() as session:
            settings_row = get_or_create_settings(session)
            assert (
                run(
                    send_daily_summary(
                        session,
                        settings=settings_row,
                        portfolio=FakePortfolio(),
                        telegram=telegram,
                    )
                )
                is None
            )


def test_daily_summary_skips_when_portfolio_is_down(settings: Settings):
    with make_client(settings) as (client, telegram, _):
        configure(client)
        with client.app.state.session_factory() as session:
            settings_row = get_or_create_settings(session)
            assert (
                run(
                    send_daily_summary(
                        session,
                        settings=settings_row,
                        portfolio=FakePortfolio(error=PortfolioError("down")),
                        telegram=telegram,
                    )
                )
                is None
            )
        assert telegram.sent == []
