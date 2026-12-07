"""Daily PnL summary: asks Portfolio /performance and posts it to Telegram."""

import asyncio
import contextlib
import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.models import Notification
from app.portfolio import PerformanceSource
from app.repository import get_or_create_settings
from app.service import send_daily_summary
from app.telegram import TelegramSender

logger = logging.getLogger(__name__)


class DailySummaryLoop:
    def __init__(
        self,
        settings: Settings,
        session_factory: sessionmaker[Session],
        portfolio: PerformanceSource,
        telegram: TelegramSender,
    ) -> None:
        self.settings = settings
        self.session_factory = session_factory
        self.portfolio = portfolio
        self.telegram = telegram
        self._task: asyncio.Task[None] | None = None

    async def start(self) -> None:
        if not self.settings.daily_summary_enabled:
            return
        self._task = asyncio.create_task(self._loop())
        logger.info("daily summary scheduled at %02d:00 UTC", self.settings.daily_summary_hour_utc)

    async def stop(self) -> None:
        if self._task is None:
            return
        self._task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await self._task
        self._task = None

    async def _loop(self) -> None:
        while True:
            await asyncio.sleep(self.seconds_until_next_run())
            await self.run_once()

    def seconds_until_next_run(self, now: datetime | None = None) -> float:
        return seconds_until_next_run(self.settings.daily_summary_hour_utc, now)

    async def run_once(self) -> Notification | None:
        with self.session_factory() as session:
            settings = get_or_create_settings(session)
            return await send_daily_summary(
                session,
                settings=settings,
                portfolio=self.portfolio,
                telegram=self.telegram,
            )


def seconds_until_next_run(hour_utc: int, now: datetime | None = None) -> float:
    """Seconds until the next `hour_utc:00` UTC (today or tomorrow)."""
    current = now or datetime.now(UTC)
    target = current.replace(hour=hour_utc, minute=0, second=0, microsecond=0)
    if target <= current:
        target += timedelta(days=1)
    return (target - current).total_seconds()
