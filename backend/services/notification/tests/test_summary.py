import asyncio
from datetime import UTC, datetime

from app.config import Settings
from app.portfolio import PortfolioError
from app.repository import get_or_create_settings
from app.summary import DailySummaryLoop, seconds_until_next_run
from tests.conftest import FakePortfolio, make_client

CHAT = "-1001234567890"


def run(coro):
    return asyncio.run(coro)


def loop_settings(settings: Settings, **overrides) -> Settings:
    values = {
        "database_url": settings.database_url,
        "start_consumer": False,
        "daily_summary_enabled": True,
        "rabbitmq_url": "",
    }
    values.update(overrides)
    return Settings(**values)


def test_seconds_until_next_run_later_today():
    now = datetime(2026, 12, 7, 10, 0, tzinfo=UTC)
    assert seconds_until_next_run(0, now) == 14 * 3600


def test_seconds_until_next_run_exact_hour_rolls_to_tomorrow():
    now = datetime(2026, 12, 7, 0, 0, tzinfo=UTC)
    assert seconds_until_next_run(0, now) == 24 * 3600


def test_seconds_until_next_run_after_today():
    now = datetime(2026, 12, 7, 23, 30, tzinfo=UTC)
    assert seconds_until_next_run(0, now) == 30 * 60


def test_run_once_sends_the_daily_summary(settings: Settings):
    with make_client(settings) as (client, telegram, _):
        client.put(
            "/settings",
            json={"events": [], "telegram_chat_id": CHAT, "muted": False},
        )
        loop = DailySummaryLoop(
            loop_settings(settings), client.app.state.session_factory, FakePortfolio(), telegram
        )

        notification = run(loop.run_once())

        assert notification is not None
        assert notification.event == "daily.summary"
        assert telegram.sent[0][1].startswith("📊 Daily summary")


def test_run_once_survives_a_down_portfolio(settings: Settings):
    with make_client(settings) as (client, telegram, _):
        client.put(
            "/settings",
            json={"events": [], "telegram_chat_id": CHAT, "muted": False},
        )
        loop = DailySummaryLoop(
            loop_settings(settings),
            client.app.state.session_factory,
            FakePortfolio(error=PortfolioError("down")),
            telegram,
        )
        assert run(loop.run_once()) is None
        assert telegram.sent == []


def test_start_and_stop_manage_the_task(settings: Settings):
    with make_client(settings) as (client, telegram, _):
        loop = DailySummaryLoop(
            loop_settings(settings), client.app.state.session_factory, FakePortfolio(), telegram
        )

        async def scenario() -> None:
            await loop.start()
            assert loop._task is not None
            await loop.stop()
            assert loop._task is None

        run(scenario())


def test_disabled_summary_does_not_start(settings: Settings):
    with make_client(settings) as (client, telegram, _):
        loop = DailySummaryLoop(
            loop_settings(settings, daily_summary_enabled=False),
            client.app.state.session_factory,
            FakePortfolio(),
            telegram,
        )
        run(loop.start())
        assert loop._task is None


def test_settings_row_exists_after_startup(settings: Settings):
    with make_client(settings) as (client, _, _), client.app.state.session_factory() as session:
        row = get_or_create_settings(session)
        assert row.id == 1
