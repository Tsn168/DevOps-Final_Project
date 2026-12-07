"""In-memory storage for orders and risk rules.

Replaced by trading-db (SQLAlchemy + Alembic) once the service template's DB
setup exists. Keep the method names so that swap only touches this file.
"""

from itertools import islice

from app.domain.models import OrderResult, OrderStatus, RiskRules


class OrderStore:
    def __init__(self) -> None:
        self._orders: dict[str, OrderResult] = {}

    def add(self, order: OrderResult) -> None:
        self._orders[order.id] = order

    def get(self, order_id: str) -> OrderResult | None:
        return self._orders.get(order_id)

    def list(
        self, status: OrderStatus | None = None, symbol: str | None = None, limit: int = 100
    ) -> list[OrderResult]:
        """Newest first."""
        orders = sorted(self._orders.values(), key=lambda o: o.created_at, reverse=True)
        matching = (
            o
            for o in orders
            if (status is None or o.status is status) and (symbol is None or o.symbol == symbol)
        )
        return list(islice(matching, limit))


class RiskRulesStore:
    def __init__(self, rules: RiskRules | None = None) -> None:
        self._rules = rules or RiskRules()

    def get(self) -> RiskRules:
        return self._rules

    def set(self, rules: RiskRules) -> RiskRules:
        self._rules = rules
        return rules
