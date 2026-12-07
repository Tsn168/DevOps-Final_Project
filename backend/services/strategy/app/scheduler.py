"""Background loop that evaluates every enabled strategy on an interval."""

import asyncio
import contextlib
import logging

from sqlalchemy.orm import Session, sessionmaker

from app.clients import MarketDataSource, OrderPlacer
from app.config import Settings
from app.events import EventPublisher
from app.repository import list_enabled_strategies
from app.service import evaluate_strategy

logger = logging.getLogger(__name__)


class EvaluationScheduler:
    def __init__(
        self,
        settings: Settings,
        session_factory: sessionmaker[Session],
        market: MarketDataSource,
        order_placer: OrderPlacer,
        publisher: EventPublisher,
    ) -> None:
        self.settings = settings
        self.session_factory = session_factory
        self.market = market
        self.order_placer = order_placer
        self.publisher = publisher
        self._task: asyncio.Task[None] | None = None

    async def start(self) -> None:
        if self.settings.evaluation_interval_seconds <= 0:
            return
        self._task = asyncio.create_task(self._loop())
        logger.info("evaluation loop started every %ss", self.settings.evaluation_interval_seconds)

    async def stop(self) -> None:
        if self._task is None:
            return
        self._task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await self._task
        self._task = None

    async def _loop(self) -> None:
        while True:
            await self.run_once()
            await asyncio.sleep(self.settings.evaluation_interval_seconds)

    async def run_once(self) -> int:
        """Evaluate all enabled strategies; one failure never stops the others."""
        evaluated = 0
        with self.session_factory() as session:
            for strategy in list_enabled_strategies(session):
                try:
                    await evaluate_strategy(
                        strategy,
                        session=session,
                        market=self.market,
                        order_placer=self.order_placer,
                        publisher=self.publisher,
                        settings=self.settings,
                    )
                    evaluated += 1
                except Exception:  # noqa: BLE001 - keep the loop alive
                    logger.exception("evaluation failed for strategy %s", strategy.id)
        return evaluated
