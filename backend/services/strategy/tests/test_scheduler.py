import asyncio
from decimal import Decimal

from app.config import Settings
from app.domain.engine import evaluate
from app.repository import DEFAULT_STRATEGY_ID
from app.scheduler import EvaluationScheduler
from tests.conftest import BUY_CANDLES, make_client


def _scheduler(client, settings, market, trading, publisher) -> EvaluationScheduler:
    return EvaluationScheduler(settings, client.app.state.session_factory, market, trading, publisher)


def test_run_once_evaluates_every_enabled_strategy(settings: Settings):
    with make_client(settings) as (client, market, trading, publisher):
        scheduler = _scheduler(client, settings, market, trading, publisher)
        assert asyncio.run(scheduler.run_once()) == 1
        assert len(trading.orders) == 1


def test_run_once_skips_disabled_strategies(settings: Settings):
    with make_client(settings) as (client, market, trading, publisher):
        client.put(f"/strategies/{DEFAULT_STRATEGY_ID}", json={"enabled": False})
        scheduler = _scheduler(client, settings, market, trading, publisher)
        assert asyncio.run(scheduler.run_once()) == 0
        assert trading.orders == []


def test_run_once_keeps_going_when_a_strategy_fails(settings: Settings):
    with make_client(settings, market_error=RuntimeError("boom")) as (
        client,
        market,
        trading,
        publisher,
    ):
        scheduler = _scheduler(client, settings, market, trading, publisher)
        assert asyncio.run(scheduler.run_once()) == 0


def test_start_and_stop_manage_the_background_task(settings: Settings):
    loop_settings = Settings(
        database_url=settings.database_url,
        start_scheduler=True,
        evaluation_interval_seconds=0.01,
        rabbitmq_url="",
    )
    with make_client(loop_settings) as (client, market, trading, publisher):
        scheduler = _scheduler(client, loop_settings, market, trading, publisher)

        async def scenario() -> None:
            await scheduler.start()
            await asyncio.sleep(0.05)
            await scheduler.stop()

        asyncio.run(scenario())
        assert trading.orders  # at least one evaluation ran


def test_engine_agrees_with_the_seeded_params():
    # Guards the README §4.2 example: SMA(9)/SMA(21) on the test candles is a BUY.
    from app.domain.engine import StrategyParams

    assert evaluate(BUY_CANDLES, StrategyParams()).signal.value == "BUY"


def test_seeded_trade_quantity_is_used():
    from app.domain.engine import StrategyParams

    assert StrategyParams().trade_quantity == Decimal("0.01")
