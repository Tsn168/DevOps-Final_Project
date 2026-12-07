"""Database engine, session factory and the trading-db tables.

The schema is also captured in alembic/versions/0001_initial.py.
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, Engine, Integer, Numeric, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker
from sqlalchemy.pool import StaticPool


class Base(DeclarativeBase):
    pass


class OrderRow(Base):
    __tablename__ = "orders"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    symbol: Mapped[str] = mapped_column(String(32), index=True)
    side: Mapped[str] = mapped_column(String(4))
    quantity: Mapped[Decimal] = mapped_column(Numeric(28, 8))
    status: Mapped[str] = mapped_column(String(8), index=True)
    fill_price: Mapped[Decimal | None] = mapped_column(Numeric(28, 8))
    fee: Mapped[Decimal | None] = mapped_column(Numeric(28, 8))
    notional: Mapped[Decimal | None] = mapped_column(Numeric(28, 8))
    stop_loss_price: Mapped[Decimal | None] = mapped_column(Numeric(28, 8))
    reject_reason: Mapped[str | None] = mapped_column(String(32))
    reject_detail: Mapped[str | None] = mapped_column(Text)
    signal_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class RiskRulesRow(Base):
    """Single row (id = 1): the current risk limits."""

    __tablename__ = "risk_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    max_position_pct: Mapped[Decimal] = mapped_column(Numeric(10, 4))
    stop_loss_pct: Mapped[Decimal] = mapped_column(Numeric(10, 4))
    max_open_orders: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


def make_engine(url: str) -> Engine:
    if url.startswith("sqlite"):
        # In-memory SQLite is shared across TestClient threads.
        if url in {"sqlite://", "sqlite:///:memory:"}:
            return create_engine(url, connect_args={"check_same_thread": False}, poolclass=StaticPool)
        return create_engine(url, connect_args={"check_same_thread": False})
    return create_engine(url, pool_pre_ping=True)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)
