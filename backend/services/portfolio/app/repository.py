"""Deterministic ledger math and database access for the portfolio.

Every amount is a `Decimal` quantised to 8 places; there is no `float` in the
arithmetic (README §3.4, checklist A4).
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from threading import RLock

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Account, Position, Trade, utcnow
from app.schemas import TradeRequest

CURRENCY = "USDT"
ZERO = Decimal(0)
PLACES = Decimal("0.00000001")
# Numeric(24, 8): 16 digits before the point, 8 after. PostgreSQL rejects
# anything larger, so fail loudly here instead of at COMMIT time.
MAX_MONEY = Decimal(10) ** 16 - PLACES


class SellExceedsHoldings(Exception):
    """A SELL asks for more than the portfolio currently holds."""


class AmountOutOfRange(Exception):
    """A computed amount (or the request that produced it) does not fit Numeric(24, 8)."""


# SQLite has no `SELECT ... FOR UPDATE`, so on SQLite the row lock below does
# nothing and two concurrent fills can interleave. SQLite is only the zero-setup
# local database (the documented Docker deployment is PostgreSQL), and the dev
# server runs a single uvicorn worker, so one process-wide lock is enough to make
# it correct there without blocking concurrent readers on other connections.
_SQLITE_WRITE_LOCK = RLock()


def q8(value: Decimal) -> Decimal:
    """Round to the 8 decimal places stored by Numeric(24, 8).

    Raises `AmountOutOfRange` for values the column cannot store, instead of
    letting `decimal.InvalidOperation` escape as an HTTP 500.
    """
    if not value.is_finite():
        raise AmountOutOfRange(f"amount is not finite: {value!r}")
    try:
        rounded = value.quantize(PLACES, rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise AmountOutOfRange(f"amount overflows Numeric(24, 8): {value!r}") from exc
    if abs(rounded) > MAX_MONEY:
        raise AmountOutOfRange(f"amount overflows Numeric(24, 8): {value!r}")
    return rounded


def q8_display(value: Decimal) -> Decimal:
    """Round for a response body, which is not constrained by the column width.

    Read-only aggregates may legitimately exceed `Numeric(24, 8)` (an absurd
    mark price times a large position); the API must still answer rather than
    500, so an unquantisable value is returned unrounded.
    """
    try:
        return value.quantize(PLACES, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        return value


@dataclass(frozen=True)
class RecordedTrade:
    trade: Trade
    created: bool  # False = a replay of an order_id that was already recorded


# --------------------------------------------------------------------------- #
# Account
# --------------------------------------------------------------------------- #


def ensure_account(session: Session, starting_balance: Decimal) -> Account:
    """Create the demo account once, so a fresh database is usable immediately."""
    account = session.get(Account, 1)
    if account is not None:
        return account
    account = Account(id=1, currency=CURRENCY, cash=q8(starting_balance))
    session.add(account)
    try:
        session.commit()
    except IntegrityError:
        # A concurrent first request seeded it; use theirs.
        session.rollback()
        seeded = session.get(Account, 1)
        if seeded is None:
            raise
        return seeded
    session.refresh(account)
    return account


def _lock_account(session: Session, starting_balance: Decimal) -> Account:
    """Load the account with a row lock so fills are applied one at a time.

    Without this, two concurrent SELLs of the same unit both read `quantity=1`,
    both record a trade and both credit the cash (lost update / write skew).
    The single account row is the natural serialisation point for the ledger.
    SQLite ignores `FOR UPDATE`; `record_trade` takes `_SQLITE_WRITE_LOCK` there
    instead.
    """
    account = session.scalar(select(Account).where(Account.id == 1).with_for_update())
    if account is not None:
        return account
    return ensure_account(session, starting_balance)


def _lock_position(session: Session, symbol: str) -> Position | None:
    return session.scalar(select(Position).where(Position.symbol == symbol).with_for_update())


def reset_portfolio(session: Session, starting_balance: Decimal) -> Account:
    """Back to the starting balance with an empty ledger (POST /reset)."""
    session.execute(delete(Trade))
    session.execute(delete(Position))
    account = session.get(Account, 1)
    if account is None:
        account = Account(id=1, currency=CURRENCY)
        session.add(account)
    account.cash = q8(starting_balance)
    account.currency = CURRENCY
    account.updated_at = utcnow()
    session.commit()
    session.refresh(account)
    return account


# --------------------------------------------------------------------------- #
# Ledger
# --------------------------------------------------------------------------- #


def get_trade_by_order_id(session: Session, order_id: str) -> Trade | None:
    return session.scalar(select(Trade).where(Trade.order_id == order_id))


def record_trade(session: Session, body: TradeRequest, starting_balance: Decimal) -> RecordedTrade:
    """Apply one fill. Idempotent on `order_id`: a replay records nothing."""
    if session.get_bind().dialect.name == "sqlite":
        with _SQLITE_WRITE_LOCK:
            return _record_trade_locked(session, body, starting_balance)
    return _record_trade_locked(session, body, starting_balance)


def _record_trade_locked(session: Session, body: TradeRequest, starting_balance: Decimal) -> RecordedTrade:
    existing = get_trade_by_order_id(session, body.order_id)
    if existing is not None:
        return RecordedTrade(existing, created=False)

    # Lock before reading: the balance check and the average-entry update are
    # both read-modify-write, so two concurrent fills must not interleave.
    account = _lock_account(session, starting_balance)
    position = _lock_position(session, body.symbol)
    if position is None:
        position = Position(symbol=body.symbol, quantity=ZERO, avg_entry_price=ZERO, realized_pnl=ZERO)
        session.add(position)

    old_qty = position.quantity
    old_avg = position.avg_entry_price
    price = body.price
    qty = body.quantity
    fee = body.fee

    # Every amount is computed and range-checked before anything is mutated, so
    # a rejected fill cannot leave a half-applied ledger behind.
    try:
        if body.side == "BUY":
            new_qty = old_qty + qty
            new_avg = q8((old_qty * old_avg + qty * price) / new_qty)
            new_cash = q8(account.cash - (qty * price + fee))
            new_realized = position.realized_pnl
            realized = ZERO
        else:
            if qty > old_qty:
                raise SellExceedsHoldings(f"cannot sell {qty:.8f} {body.symbol}: only {old_qty:.8f} held")
            new_qty = q8(old_qty - qty)
            # A partial sell keeps the average entry; only a full exit resets it.
            new_avg = ZERO if qty == old_qty else old_avg
            realized = q8((price - old_avg) * qty - fee)
            new_realized = q8(position.realized_pnl + realized)
            new_cash = q8(account.cash + (qty * price - fee))

        trade = Trade(
            order_id=body.order_id,
            symbol=body.symbol,
            side=body.side,
            quantity=q8(qty),
            price=q8(price),
            fee=q8(fee),
            realized_pnl=realized,
            created_at=utcnow(),
        )
    except AmountOutOfRange:
        session.rollback()
        raise

    position.quantity = new_qty
    position.avg_entry_price = new_avg
    position.realized_pnl = new_realized
    account.cash = new_cash
    account.updated_at = utcnow()
    session.add(trade)
    try:
        session.commit()
    except IntegrityError:
        # Two replicas raced past the idempotency check above. The unique index
        # on order_id stopped the duplicate; return the winner's trade instead
        # of a 500.
        session.rollback()
        winner = get_trade_by_order_id(session, body.order_id)
        if winner is None:
            raise
        return RecordedTrade(winner, created=False)
    session.refresh(trade)
    session.refresh(position)
    return RecordedTrade(trade, created=True)


def list_trades(session: Session, *, symbol: str | None = None, limit: int = 100) -> list[Trade]:
    statement = select(Trade).order_by(Trade.created_at.desc(), Trade.id.desc()).limit(limit)
    if symbol:
        statement = statement.where(Trade.symbol == symbol)
    return list(session.scalars(statement))


def list_positions(session: Session) -> list[Position]:
    """Only open positions (quantity > 0), by symbol."""
    return list(session.scalars(select(Position).where(Position.quantity > 0).order_by(Position.symbol)))


def count_trades(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(Trade)) or 0


def realized_total(session: Session) -> Decimal:
    """Sum of the realised PnL of every closed fill."""
    return q8_display(session.scalar(select(func.coalesce(func.sum(Trade.realized_pnl), 0))) or ZERO)


def realized_today(session: Session, *, now: datetime | None = None) -> Decimal:
    """Sum of the realised PnL of fills closed since 00:00 UTC of the current UTC day."""
    current = now if now is not None else datetime.now(UTC)
    if current.tzinfo is None:
        current = current.replace(tzinfo=UTC)
    boundary = current.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    # SQLite stores DateTime(timezone=True) as an offset-less wall clock and its
    # dialect discards the tzinfo of a bound parameter, keeping only the clock
    # reading. An aware boundary in another zone would therefore silently move
    # the day window by that offset; convert to UTC first and bind it naive, the
    # same space the column holds. PostgreSQL keeps the offset and needs no help.
    if session.get_bind().dialect.name == "sqlite":
        boundary = boundary.replace(tzinfo=None)
    statement = select(func.coalesce(func.sum(Trade.realized_pnl), 0)).where(Trade.created_at >= boundary)
    return q8_display(session.scalar(statement) or ZERO)


def win_rate(session: Session) -> float:
    """Percentage (0..100) of closed SELL trades that made money; 0.0 when none closed."""
    closed = session.scalar(select(func.count()).select_from(Trade).where(Trade.side == "SELL")) or 0
    if not closed:
        return 0.0
    wins = (
        session.scalar(
            select(func.count()).select_from(Trade).where(Trade.side == "SELL", Trade.realized_pnl > 0)
        )
        or 0
    )
    average = (Decimal(wins) / Decimal(closed)) * 100
    return float(average.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def equity(cash: Decimal, positions: list[Position], marks: dict[str, Decimal]) -> Decimal:
    """cash + Σ(quantity × mark price)."""
    value = sum((position.quantity * marks[position.symbol] for position in positions), ZERO)
    return q8_display(cash + value)


def unrealized_total(positions: list[Position], marks: dict[str, Decimal]) -> Decimal:
    """Σ quantity × (mark price − average entry price)."""
    value = sum(
        (position.quantity * (marks[position.symbol] - position.avg_entry_price) for position in positions),
        ZERO,
    )
    return q8_display(value)
