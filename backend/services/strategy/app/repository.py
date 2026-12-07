"""Database access for strategies and signals."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.engine import StrategyParams
from app.models import Signal, Strategy

DEFAULT_STRATEGY_ID = "sma-btc"
DEFAULT_STRATEGY_NAME = "SMA crossover"


def seed_default_strategy(session: Session) -> None:
    """Create the demo strategy once, so a fresh database is usable immediately."""
    if session.scalar(select(Strategy).limit(1)) is not None:
        return
    session.add(
        Strategy(
            id=DEFAULT_STRATEGY_ID,
            name=DEFAULT_STRATEGY_NAME,
            symbol="BTC/USDT",
            enabled=True,
            params=StrategyParams().model_dump(mode="json"),
        )
    )
    session.commit()


def list_strategies(session: Session) -> list[Strategy]:
    return list(session.scalars(select(Strategy).order_by(Strategy.created_at)))


def get_strategy(session: Session, strategy_id: str) -> Strategy | None:
    return session.get(Strategy, strategy_id)


def list_enabled_strategies(session: Session) -> list[Strategy]:
    return list(session.scalars(select(Strategy).where(Strategy.enabled.is_(True))))


def add_signal(session: Session, signal: Signal) -> Signal:
    session.add(signal)
    session.commit()
    session.refresh(signal)
    return signal


def list_signals(session: Session, *, symbol: str | None = None, limit: int = 100) -> list[Signal]:
    statement = select(Signal).order_by(Signal.created_at.desc()).limit(limit)
    if symbol:
        statement = statement.where(Signal.symbol == symbol)
    return list(session.scalars(statement))
