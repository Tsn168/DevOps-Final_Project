"""Mark-to-market orchestration shared by /positions, /performance, /trades and /metrics."""

import logging
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from sqlalchemy.orm import Session

from app import repository
from app.config import Settings
from app.market import MarketDataClient, MarketDataUnavailable
from app.metrics import portfolio_equity_usd
from app.models import Position

logger = logging.getLogger("app.service")

Source = Literal["market_data", "fallback"]


@dataclass(frozen=True)
class Marks:
    prices: dict[str, Decimal]
    source: Source  # aggregate: "fallback" if any symbol degraded
    sources: dict[str, Source]


async def collect_marks(
    positions: list[Position],
    market: MarketDataClient,
    *,
    request_id: str | None,
    cache: dict[str, Decimal],
    strict: bool,
) -> Marks:
    """Mark every open position, degrading gracefully when Market Data is down.

    README §4.3 (fault isolation): a dead Market Data must not 500 the accounting
    book. An unreachable price falls back to the last known price, else the
    average entry price (which makes unrealised PnL 0), and the response is
    flagged with `mark_price_source: fallback`. `strict` turns this into a
    `MarketDataUnavailable` instead, for callers that would rather fail.
    """
    prices: dict[str, Decimal] = {}
    sources: dict[str, Source] = {}
    degraded = False
    for position in positions:
        try:
            price = await market.get_price(position.symbol, request_id)
            sources[position.symbol] = "market_data"
            cache[position.symbol] = price
        except MarketDataUnavailable as exc:
            logger.warning(
                "mark price unavailable; using a fallback price",
                extra={"request_id": request_id, "symbol": position.symbol, "error": str(exc)},
            )
            if strict:
                raise
            price = cache.get(position.symbol)
            if price is None:
                # No real price was ever seen; mark at the entry price so the
                # unrealised PnL is exactly 0 instead of a fabricated number.
                price = position.avg_entry_price
            sources[position.symbol] = "fallback"
            degraded = True
        prices[position.symbol] = price
        # Only a genuine market price is remembered as "last known". Caching the
        # entry price would survive a later BUY that moves the average entry and
        # turn a documented zero PnL into a stale non-zero one.
    return Marks(prices, "fallback" if degraded else "market_data", sources)


def refresh_equity_gauge(
    session: Session, settings: Settings, marks: dict[str, Decimal] | None = None
) -> None:
    """Point `atb_portfolio_equity_usd` at the current equity.

    Uses only cached mark prices (never the network) so a Prometheus scrape is
    cheap and cannot block on Market Data.
    """
    account = repository.ensure_account(session, settings.starting_balance)
    positions = repository.list_positions(session)
    cached = marks or {}
    prices = {
        position.symbol: cached.get(position.symbol, position.avg_entry_price) for position in positions
    }
    portfolio_equity_usd.set(float(repository.equity(account.cash, positions, prices)))
