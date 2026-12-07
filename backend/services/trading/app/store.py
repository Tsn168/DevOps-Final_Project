"""trading-db access for orders and risk rules."""

from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.db import OrderRow, RiskRulesRow
from app.domain.models import MONEY_PLACES, OrderResult, OrderStatus, RiskRules

_MONEY_FIELDS = ("quantity", "fill_price", "fee", "notional", "stop_loss_price")
_RULES_ID = 1


def _utc(value: datetime) -> datetime:
    # SQLite drops the timezone; everything we store is UTC.
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _plain(value: Decimal) -> Decimal:
    """Decimal("10.0000") -> Decimal("10"), without switching to scientific notation."""
    s = f"{value:f}"
    return Decimal(s.rstrip("0").rstrip(".") if "." in s else s)


def _to_order(row: OrderRow) -> OrderResult:
    data = {column.key: getattr(row, column.key) for column in OrderRow.__table__.columns}
    for field in _MONEY_FIELDS:
        if data[field] is not None:
            data[field] = Decimal(data[field]).quantize(MONEY_PLACES)
    data["created_at"] = _utc(data["created_at"])
    return OrderResult.model_validate(data)


class OrderStore:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._sessions = session_factory

    def add(self, order: OrderResult) -> OrderResult:
        """Saves the order and returns it as stored (amounts with 8 decimal places)."""
        row = OrderRow(**order.model_dump())
        with self._sessions() as session:
            session.add(row)
            session.commit()
        return _to_order(row)

    def get(self, order_id: str) -> OrderResult | None:
        with self._sessions() as session:
            row = session.get(OrderRow, order_id)
            return _to_order(row) if row else None

    def list(
        self, status: OrderStatus | None = None, symbol: str | None = None, limit: int = 100
    ) -> list[OrderResult]:
        """Newest first."""
        statement = select(OrderRow).order_by(OrderRow.created_at.desc()).limit(limit)
        if status is not None:
            statement = statement.where(OrderRow.status == status)
        if symbol is not None:
            statement = statement.where(OrderRow.symbol == symbol)
        with self._sessions() as session:
            return [_to_order(row) for row in session.scalars(statement)]

    def ping(self) -> bool:
        try:
            with self._sessions() as session:
                session.execute(text("SELECT 1"))
            return True
        except SQLAlchemyError:
            return False


class RiskRulesStore:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._sessions = session_factory

    def seed(self) -> None:
        """Store the default limits once, so a fresh database is usable immediately."""
        with self._sessions() as session:
            if session.get(RiskRulesRow, _RULES_ID) is None:
                self._write(session, RiskRules())

    def get(self) -> RiskRules:
        with self._sessions() as session:
            row = session.get(RiskRulesRow, _RULES_ID)
            if row is None:
                return RiskRules()
            return RiskRules(
                max_position_pct=_plain(row.max_position_pct),
                stop_loss_pct=_plain(row.stop_loss_pct),
                max_open_orders=row.max_open_orders,
            )

    def set(self, rules: RiskRules) -> RiskRules:
        with self._sessions() as session:
            self._write(session, rules)
        return self.get()

    @staticmethod
    def _write(session: Session, rules: RiskRules) -> None:
        session.merge(RiskRulesRow(id=_RULES_ID, updated_at=datetime.now(UTC), **rules.model_dump()))
        session.commit()
