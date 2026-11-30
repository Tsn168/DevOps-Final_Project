"""Broker adapters. PaperBroker simulates fills; real brokers (Binance testnet,
MT5) can be added later behind the same interface (README §2)."""

from abc import ABC, abstractmethod
from decimal import Decimal

from app.domain.models import MONEY_PLACES, Fill, OrderRequest, OrderSide


class InvalidPriceError(ValueError):
    """Raised when the market price can't be used to fill an order."""


class BrokerAdapter(ABC):
    name: str

    @abstractmethod
    def quote(self, order: OrderRequest, market_price: Decimal) -> Fill:
        """Estimate the fill without executing it (used by the risk check)."""

    @abstractmethod
    def execute(self, order: OrderRequest, market_price: Decimal) -> Fill:
        """Execute the order and return the actual fill."""


class PaperBroker(BrokerAdapter):
    """Fills instantly at the market price, adjusted for slippage, plus a fee.

    Percentages are given in percent, e.g. fee_pct=0.1 means 0.1 %.
    """

    name = "paper"

    def __init__(self, fee_pct: Decimal = Decimal("0.1"), slippage_pct: Decimal = Decimal("0.05")):
        if not (Decimal(0) <= fee_pct < 100) or not (Decimal(0) <= slippage_pct < 100):
            raise ValueError("fee_pct and slippage_pct must be between 0 and 100")
        self.fee_rate = fee_pct / 100
        self.slippage_rate = slippage_pct / 100

    def quote(self, order: OrderRequest, market_price: Decimal) -> Fill:
        if not market_price.is_finite() or market_price <= 0:
            raise InvalidPriceError(f"invalid market price: {market_price}")

        # Slippage always works against us: pay more when buying, get less when selling.
        direction = 1 if order.side is OrderSide.BUY else -1
        price = (market_price * (1 + direction * self.slippage_rate)).quantize(MONEY_PLACES)
        notional = (order.quantity * price).quantize(MONEY_PLACES)
        fee = (notional * self.fee_rate).quantize(MONEY_PLACES)
        return Fill(side=order.side, quantity=order.quantity, price=price, notional=notional, fee=fee)

    def execute(self, order: OrderRequest, market_price: Decimal) -> Fill:
        # Paper trading: the quote *is* the fill.
        return self.quote(order, market_price)
