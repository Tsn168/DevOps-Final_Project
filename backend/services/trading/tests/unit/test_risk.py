from dataclasses import replace
from decimal import Decimal

import pytest

from app.domain import risk
from app.domain.broker import PaperBroker
from app.domain.models import OrderSide, RejectReason
from tests.conftest import make_order

PRICE = Decimal(100_000)  # BTC price used in these tests


def check(order, account, rules, broker, price=PRICE):
    return risk.evaluate(order, broker.quote(order, price), account, rules)


class TestBuy:
    def test_approves_order_within_limits(self, fresh_account, rules, broker):
        # 0.01 BTC * 100,000 = 1,000 USDT = exactly 10 % of equity
        decision = check(make_order(quantity="0.01"), fresh_account, rules, broker)
        assert decision.approved
        assert decision.reason is None

    def test_rejects_above_max_position_pct(self, fresh_account, rules, broker):
        decision = check(make_order(quantity="0.0101"), fresh_account, rules, broker)
        assert not decision.approved
        assert decision.reason is RejectReason.MAX_POSITION_EXCEEDED
        assert "10% of equity" in decision.detail

    def test_existing_position_counts_towards_limit(self, fresh_account, rules, broker):
        account = replace(fresh_account, open_positions=1, position_quantity=Decimal("0.005"))
        assert check(make_order(quantity="0.005"), account, rules, broker).approved
        assert (
            check(make_order(quantity="0.006"), account, rules, broker).reason
            is RejectReason.MAX_POSITION_EXCEEDED
        )

    def test_rejects_when_cash_is_too_low(self, fresh_account, rules, broker):
        account = replace(fresh_account, cash=Decimal(500))
        decision = check(make_order(quantity="0.01"), account, rules, broker)
        assert decision.reason is RejectReason.INSUFFICIENT_BALANCE

    def test_fee_and_slippage_count_towards_cost(self, fresh_account, rules):
        broker = PaperBroker(fee_pct=Decimal("0.1"), slippage_pct=Decimal(0))
        account = replace(fresh_account, cash=Decimal(1000))
        # 1,000 notional + 1 fee > 1,000 cash
        decision = check(make_order(quantity="0.01"), account, replace_rules(rules, 50), broker)
        assert decision.reason is RejectReason.INSUFFICIENT_BALANCE

    def test_rejects_new_position_when_max_open_reached(self, fresh_account, rules, broker):
        account = replace(fresh_account, open_positions=3)
        decision = check(make_order(quantity="0.001"), account, rules, broker)
        assert decision.reason is RejectReason.MAX_OPEN_ORDERS_REACHED

    def test_adding_to_existing_position_ignores_open_limit(self, fresh_account, rules, broker):
        account = replace(fresh_account, open_positions=3, position_quantity=Decimal("0.001"))
        assert check(make_order(quantity="0.001"), account, rules, broker).approved

    def test_rejects_when_equity_is_zero(self, fresh_account, rules, broker):
        account = replace(fresh_account, equity=Decimal(0))
        assert check(make_order(), account, rules, broker).reason is RejectReason.MAX_POSITION_EXCEEDED


class TestSell:
    def test_approves_selling_what_we_hold(self, fresh_account, rules, broker):
        account = replace(fresh_account, open_positions=1, position_quantity=Decimal("0.02"))
        assert check(make_order(OrderSide.SELL, "0.02"), account, rules, broker).approved

    def test_rejects_selling_more_than_held(self, fresh_account, rules, broker):
        account = replace(fresh_account, position_quantity=Decimal("0.01"))
        decision = check(make_order(OrderSide.SELL, "0.02"), account, rules, broker)
        assert decision.reason is RejectReason.INSUFFICIENT_POSITION
        assert "holding 0.01" in decision.detail


class TestStopLoss:
    def test_stop_loss_price(self):
        assert risk.stop_loss_price(Decimal(100_000), Decimal(5)) == Decimal("95000.00000000")

    @pytest.mark.parametrize(
        "current, hit",
        [(Decimal(96_000), False), (Decimal(95_000), True), (Decimal(90_000), True)],
    )
    def test_is_stop_loss_hit(self, current, hit):
        assert risk.is_stop_loss_hit(Decimal(100_000), current, Decimal(5)) is hit


def replace_rules(rules, max_position_pct):
    return rules.model_copy(update={"max_position_pct": Decimal(max_position_pct)})
