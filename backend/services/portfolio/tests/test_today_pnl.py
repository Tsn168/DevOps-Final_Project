"""`realized_today`: the per-day half of /performance (README §3.7, "today's PnL")."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import update
from sqlalchemy.orm import Session

from app import repository
from app.models import Trade
from app.schemas import TradeRequest

START = Decimal("10000")


def record(session: Session, **fields: Any) -> repository.RecordedTrade:
    payload = {
        "order_id": "ord-1",
        "symbol": "BTC/USDT",
        "side": "BUY",
        "quantity": "1",
        "price": "100",
        "fee": "0",
        **fields,
    }
    return repository.record_trade(session, TradeRequest.model_validate(payload), START)


def backdate(session: Session, order_id: str, created_at: datetime) -> None:
    """Move an already-recorded fill in time, through the ORM, and commit."""
    session.execute(update(Trade).where(Trade.order_id == order_id).values(created_at=created_at))
    session.commit()


def test_a_fill_recorded_now_is_in_todays_total(session: Session):
    record(session, order_id="buy", quantity="1", price="100", fee="0")
    record(session, order_id="sell", side="SELL", quantity="1", price="110", fee="0")  # +10

    assert repository.realized_today(session) == Decimal("10.00000000")


def test_yesterdays_fill_is_excluded(session: Session):
    record(session, order_id="buy", quantity="1", price="100", fee="0")
    record(session, order_id="sell", side="SELL", quantity="1", price="110", fee="0")  # +10
    backdate(session, "sell", datetime.now(UTC) - timedelta(days=1))

    assert repository.realized_today(session) == Decimal("0.00000000")
    # Lifetime realised PnL still counts it; only the daily figure is scoped.
    assert repository.realized_total(session) == Decimal("10.00000000")


def test_a_losing_sell_contributes_a_negative_amount(session: Session):
    record(session, order_id="buy", quantity="1", price="100", fee="0")
    record(session, order_id="sell", side="SELL", quantity="1", price="90", fee="0")  # -10

    assert repository.realized_today(session) == Decimal("-10.00000000")


def test_an_empty_ledger_is_zero(session: Session):
    total = repository.realized_today(session)

    assert total == Decimal(0)
    assert isinstance(total, Decimal)


def test_the_utc_day_boundary_includes_midnight_and_excludes_the_last_second(session: Session):
    midnight = datetime(2026, 12, 7, 0, 0, 0, tzinfo=UTC)
    session.add(
        Trade(
            order_id="last-second",
            symbol="BTC/USDT",
            side="SELL",
            quantity=Decimal("1"),
            price=Decimal("110"),
            fee=Decimal(0),
            realized_pnl=Decimal("100"),
            created_at=midnight - timedelta(seconds=1),  # 23:59:59 the previous day
        )
    )
    session.add(
        Trade(
            order_id="first-second",
            symbol="BTC/USDT",
            side="SELL",
            quantity=Decimal("1"),
            price=Decimal("100.5"),
            fee=Decimal(0),
            realized_pnl=Decimal("5"),
            created_at=midnight,  # 00:00:00 today, included
        )
    )
    session.commit()

    assert repository.realized_today(session, now=datetime(2026, 12, 7, 12, 0, tzinfo=UTC)) == Decimal(
        "5.00000000"
    )
