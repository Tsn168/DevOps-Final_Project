"""Order decision flow: price check -> broker quote -> risk check -> fill.

The HTTP layer (once the service template exists) fetches the market price and
account snapshot from Market Data / Portfolio, calls `process_order`, then
records the fill in Portfolio and publishes the event.
"""

from datetime import datetime
from decimal import Decimal

from app.domain import risk
from app.domain.broker import BrokerAdapter, InvalidPriceError
from app.domain.models import (
    AccountSnapshot,
    OrderRequest,
    OrderResult,
    OrderSide,
    OrderStatus,
    RejectReason,
    RiskRules,
)


def process_order(
    *,
    order_id: str,
    order: OrderRequest,
    market_price: Decimal,
    account: AccountSnapshot,
    rules: RiskRules,
    broker: BrokerAdapter,
    now: datetime,
) -> OrderResult:
    try:
        quote = broker.quote(order, market_price)
    except InvalidPriceError as exc:
        return reject_order(order_id, order, RejectReason.INVALID_PRICE, str(exc), now)

    decision = risk.evaluate(order, quote, account, rules)
    if decision.reason is not None:
        return reject_order(order_id, order, decision.reason, decision.detail, now)

    fill = broker.execute(order, market_price)
    return OrderResult(
        id=order_id,
        symbol=order.symbol,
        side=order.side,
        quantity=fill.quantity,
        status=OrderStatus.FILLED,
        fill_price=fill.price,
        fee=fill.fee,
        notional=fill.notional,
        stop_loss_price=(
            risk.stop_loss_price(fill.price, rules.stop_loss_pct) if order.side is OrderSide.BUY else None
        ),
        signal_id=order.signal_id,
        created_at=now,
    )


def reject_order(
    order_id: str,
    order: OrderRequest,
    reason: RejectReason,
    detail: str | None,
    now: datetime,
) -> OrderResult:
    """Also used by the HTTP layer when Portfolio/Market Data is down (DEPENDENCY_UNAVAILABLE)."""
    return OrderResult(
        id=order_id,
        symbol=order.symbol,
        side=order.side,
        quantity=order.quantity,
        status=OrderStatus.REJECTED,
        reject_reason=reason,
        reject_detail=detail,
        signal_id=order.signal_id,
        created_at=now,
    )
