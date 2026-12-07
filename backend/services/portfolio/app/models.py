"""ORM tables for portfolio-db. Schema also captured in alembic/versions/0001_initial.py."""

from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import DateTime, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

MONEY = Numeric(24, 8)


def utcnow() -> datetime:
    return datetime.now(UTC)


class Account(Base):
    """Single row (id=1) holding the virtual cash balance."""

    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    currency: Mapped[str] = mapped_column(String(8), default="USDT")
    cash: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Position(Base):
    __tablename__ = "positions"

    symbol: Mapped[str] = mapped_column(String(32), primary_key=True)
    quantity: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0))
    avg_entry_price: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0))
    realized_pnl: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0))


class Trade(Base):
    __tablename__ = "trades"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # Unique: POST /trades is idempotent, a replayed order_id must not record twice.
    order_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    symbol: Mapped[str] = mapped_column(String(32), index=True)
    side: Mapped[str] = mapped_column(String(8))
    quantity: Mapped[Decimal] = mapped_column(MONEY)
    price: Mapped[Decimal] = mapped_column(MONEY)
    fee: Mapped[Decimal] = mapped_column(MONEY)
    # Realised PnL of this fill (SELL only, always 0 for BUY); drives the win rate.
    realized_pnl: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
