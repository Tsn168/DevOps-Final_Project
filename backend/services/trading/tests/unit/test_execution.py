from dataclasses import replace
from decimal import Decimal

from app.domain.broker import PaperBroker
from app.domain.execution import process_order, reject_order
from app.domain.models import OrderSide, OrderStatus, RejectReason
from tests.conftest import NOW, make_order


def run(order, account, rules, broker, price=Decimal(100_000)):
    return process_order(
        order_id="ord-1",
        order=order,
        market_price=price,
        account=account,
        rules=rules,
        broker=broker,
        now=NOW,
    )


def test_buy_is_filled_with_stop_loss(fresh_account, rules):
    broker = PaperBroker(fee_pct=Decimal("0.1"), slippage_pct=Decimal(0))
    result = run(make_order(quantity="0.005"), fresh_account, rules, broker)

    assert result.status is OrderStatus.FILLED
    assert result.fill_price == Decimal("100000.00000000")
    assert result.notional == Decimal("500.00000000")
    assert result.fee == Decimal("0.50000000")
    assert result.stop_loss_price == Decimal("95000.00000000")
    assert result.reject_reason is None
    assert (result.id, result.signal_id, result.created_at) == ("ord-1", "sig-1", NOW)


def test_sell_is_filled_without_stop_loss(fresh_account, rules, broker):
    account = replace(fresh_account, open_positions=1, position_quantity=Decimal("0.01"))
    result = run(make_order(OrderSide.SELL, "0.01"), account, rules, broker)
    assert result.status is OrderStatus.FILLED
    assert result.stop_loss_price is None


def test_risk_rejection_is_returned_as_rejected_order(fresh_account, rules, broker):
    result = run(make_order(quantity="1"), fresh_account, rules, broker)
    assert result.status is OrderStatus.REJECTED
    assert result.reject_reason is RejectReason.MAX_POSITION_EXCEEDED
    assert result.fill_price is None and result.fee is None


def test_invalid_price_is_rejected(fresh_account, rules, broker):
    result = run(make_order(), fresh_account, rules, broker, price=Decimal(0))
    assert result.reject_reason is RejectReason.INVALID_PRICE


def test_reject_order_for_dependency_down():
    result = reject_order(
        "ord-2", make_order(), RejectReason.DEPENDENCY_UNAVAILABLE, "portfolio timeout", NOW
    )
    assert result.status is OrderStatus.REJECTED
    assert result.reject_detail == "portfolio timeout"
