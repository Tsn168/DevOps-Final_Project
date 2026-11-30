"""Risk engine: decides whether an order may be executed."""

from dataclasses import dataclass
from decimal import Decimal

from app.domain.models import (
    MONEY_PLACES,
    AccountSnapshot,
    Fill,
    OrderRequest,
    OrderSide,
    RejectReason,
    RiskRules,
)


@dataclass(frozen=True)
class RiskDecision:
    approved: bool
    reason: RejectReason | None = None
    detail: str | None = None

    @classmethod
    def approve(cls) -> "RiskDecision":
        return cls(approved=True)

    @classmethod
    def reject(cls, reason: RejectReason, detail: str) -> "RiskDecision":
        return cls(approved=False, reason=reason, detail=detail)


def evaluate(order: OrderRequest, quote: Fill, account: AccountSnapshot, rules: RiskRules) -> RiskDecision:
    """Check an order against the risk rules, using the broker's quote for its cost."""
    if order.side is OrderSide.SELL:
        if order.quantity > account.position_quantity:
            return RiskDecision.reject(
                RejectReason.INSUFFICIENT_POSITION,
                f"holding {account.position_quantity} {order.symbol}, tried to sell {order.quantity}",
            )
        return RiskDecision.approve()

    opens_new_position = account.position_quantity == 0
    if opens_new_position and account.open_positions >= rules.max_open_orders:
        return RiskDecision.reject(
            RejectReason.MAX_OPEN_ORDERS_REACHED,
            f"{account.open_positions} positions open, limit is {rules.max_open_orders}",
        )

    max_position_value = (account.equity * rules.max_position_pct / 100).quantize(MONEY_PLACES)
    position_value_after = ((account.position_quantity + order.quantity) * quote.price).quantize(MONEY_PLACES)
    if account.equity <= 0 or position_value_after > max_position_value:
        return RiskDecision.reject(
            RejectReason.MAX_POSITION_EXCEEDED,
            f"position would be {position_value_after}, limit is {max_position_value} "
            f"({rules.max_position_pct}% of equity)",
        )

    cost = -quote.cash_delta
    if cost > account.cash:
        return RiskDecision.reject(
            RejectReason.INSUFFICIENT_BALANCE,
            f"order costs {cost} including fee, available cash is {account.cash}",
        )

    return RiskDecision.approve()


def stop_loss_price(entry_price: Decimal, stop_loss_pct: Decimal) -> Decimal:
    """Price at which a long position bought at entry_price should be closed."""
    return (entry_price * (1 - stop_loss_pct / 100)).quantize(MONEY_PLACES)


def is_stop_loss_hit(entry_price: Decimal, current_price: Decimal, stop_loss_pct: Decimal) -> bool:
    return current_price <= stop_loss_price(entry_price, stop_loss_pct)
