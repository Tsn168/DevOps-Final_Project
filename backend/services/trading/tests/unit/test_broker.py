from decimal import Decimal

import pytest

from app.domain.broker import BrokerAdapter, InvalidPriceError, PaperBroker
from app.domain.models import OrderSide
from tests.conftest import make_order


def test_paper_broker_is_a_broker_adapter():
    assert isinstance(PaperBroker(), BrokerAdapter)
    assert PaperBroker.name == "paper"


def test_buy_pays_slippage_and_fee():
    broker = PaperBroker(fee_pct=Decimal("0.1"), slippage_pct=Decimal("0.05"))
    fill = broker.execute(make_order(OrderSide.BUY, "0.01"), Decimal("100000"))

    assert fill.price == Decimal("100050.00000000")  # +0.05 %
    assert fill.notional == Decimal("1000.50000000")  # 0.01 * price
    assert fill.fee == Decimal("1.00050000")  # 0.1 % of notional
    assert fill.cash_delta == Decimal("-1001.50050000")


def test_sell_slippage_works_against_us():
    broker = PaperBroker(fee_pct=Decimal("0.1"), slippage_pct=Decimal("0.05"))
    fill = broker.execute(make_order(OrderSide.SELL, "0.01"), Decimal("100000"))

    assert fill.price == Decimal("99950.00000000")  # -0.05 %
    assert fill.cash_delta == Decimal("999.50000000") - Decimal("0.99950000")


def test_quote_equals_execute_for_paper_trading():
    broker = PaperBroker()
    order = make_order()
    assert broker.quote(order, Decimal(50_000)) == broker.execute(order, Decimal(50_000))


@pytest.mark.parametrize("price", [Decimal(0), Decimal(-1), Decimal("NaN"), Decimal("Infinity")])
def test_invalid_price_raises(price):
    with pytest.raises(InvalidPriceError):
        PaperBroker().quote(make_order(), price)


@pytest.mark.parametrize("fee, slip", [(Decimal(-1), Decimal(0)), (Decimal(0), Decimal(100))])
def test_rejects_invalid_configuration(fee, slip):
    with pytest.raises(ValueError):
        PaperBroker(fee_pct=fee, slippage_pct=slip)
