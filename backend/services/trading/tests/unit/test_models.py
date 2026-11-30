from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.domain.models import Fill, OrderRequest, OrderSide, RiskRules


class TestOrderRequest:
    def test_valid_order(self):
        order = OrderRequest(symbol="BTC/USDT", side="BUY", quantity="0.01")
        assert order.quantity == Decimal("0.01")
        assert order.side is OrderSide.BUY

    @pytest.mark.parametrize(
        "field, value",
        [
            ("quantity", "0"),
            ("quantity", "-1"),
            ("quantity", "0.000000001"),  # more than 8 decimal places
            ("symbol", "btc/usdt"),
            ("symbol", "BTCUSDT"),
            ("symbol", "BTC/USDT; DROP TABLE orders"),
            ("side", "HOLD"),
        ],
    )
    def test_rejects_invalid_input(self, field, value):
        data = {"symbol": "BTC/USDT", "side": "BUY", "quantity": "0.01", field: value}
        with pytest.raises(ValidationError):
            OrderRequest(**data)

    def test_rejects_unknown_fields(self):
        with pytest.raises(ValidationError):
            OrderRequest(symbol="BTC/USDT", side="BUY", quantity="1", price="1")


class TestRiskRules:
    def test_defaults(self):
        rules = RiskRules()
        assert (rules.max_position_pct, rules.stop_loss_pct, rules.max_open_orders) == (10, 5, 5)

    @pytest.mark.parametrize(
        "field, value",
        [
            ("max_position_pct", "0"),
            ("max_position_pct", "100.1"),
            ("stop_loss_pct", "100"),
            ("max_open_orders", 0),
            ("max_open_orders", 101),
        ],
    )
    def test_rejects_out_of_range(self, field, value):
        with pytest.raises(ValidationError):
            RiskRules(**{field: value})


class TestFill:
    def test_cash_delta_buy_pays_notional_plus_fee(self):
        fill = Fill(OrderSide.BUY, Decimal(1), Decimal(100), Decimal(100), Decimal("0.1"))
        assert fill.cash_delta == Decimal("-100.1")

    def test_cash_delta_sell_receives_notional_minus_fee(self):
        fill = Fill(OrderSide.SELL, Decimal(1), Decimal(100), Decimal(100), Decimal("0.1"))
        assert fill.cash_delta == Decimal("99.9")
