from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.domain.broker import PaperBroker
from app.domain.models import AccountSnapshot, OrderRequest, OrderSide, RiskRules

NOW = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)


@pytest.fixture
def broker() -> PaperBroker:
    # No fee / slippage keeps the arithmetic in tests easy to read.
    return PaperBroker(fee_pct=Decimal(0), slippage_pct=Decimal(0))


@pytest.fixture
def rules() -> RiskRules:
    return RiskRules(max_position_pct=Decimal(10), stop_loss_pct=Decimal(5), max_open_orders=3)


@pytest.fixture
def fresh_account() -> AccountSnapshot:
    """The demo portfolio at the start: 10,000 USDT, nothing held."""
    return AccountSnapshot(
        cash=Decimal(10_000), equity=Decimal(10_000), open_positions=0, position_quantity=Decimal(0)
    )


def make_order(side: OrderSide = OrderSide.BUY, quantity: str = "0.01", symbol: str = "BTC/USDT"):
    return OrderRequest(symbol=symbol, side=side, quantity=Decimal(quantity), signal_id="sig-1")
