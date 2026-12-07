"""Domain types shared by the risk engine, broker and API layer."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

# Prices and amounts are stored with 8 decimal places (crypto precision).
MONEY_PLACES = Decimal("0.00000001")

# ccxt-style unified symbol, e.g. "BTC/USDT"
SYMBOL_PATTERN = r"^[A-Z0-9]{2,10}/[A-Z0-9]{2,10}$"


class OrderSide(StrEnum):
    BUY = "BUY"
    SELL = "SELL"


class OrderStatus(StrEnum):
    FILLED = "FILLED"
    REJECTED = "REJECTED"


class RejectReason(StrEnum):
    INSUFFICIENT_BALANCE = "INSUFFICIENT_BALANCE"
    MAX_POSITION_EXCEEDED = "MAX_POSITION_EXCEEDED"
    MAX_OPEN_ORDERS_REACHED = "MAX_OPEN_ORDERS_REACHED"
    INSUFFICIENT_POSITION = "INSUFFICIENT_POSITION"
    INVALID_PRICE = "INVALID_PRICE"
    DEPENDENCY_UNAVAILABLE = "DEPENDENCY_UNAVAILABLE"


class OrderRequest(BaseModel):
    """Body of POST /orders (sent by the Strategy Service)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    symbol: str = Field(pattern=SYMBOL_PATTERN, examples=["BTC/USDT"])
    side: OrderSide
    quantity: Decimal = Field(gt=0, max_digits=20, decimal_places=8, examples=["0.01"])
    signal_id: str | None = Field(default=None, max_length=64)


class RiskRules(BaseModel):
    """Risk limits, editable through GET/PUT /risk-rules."""

    model_config = ConfigDict(extra="forbid")

    # 4 decimal places = what trading-db stores (Numeric(10, 4))
    max_position_pct: Decimal = Field(default=Decimal("10"), gt=0, le=100, decimal_places=4)
    stop_loss_pct: Decimal = Field(default=Decimal("5"), gt=0, lt=100, decimal_places=4)
    max_open_orders: int = Field(default=5, ge=1, le=100)


class RiskRulesUpdate(RiskRules):
    """Body of PUT /risk-rules: every field is required, so a missing one isn't silently reset."""

    @model_validator(mode="after")
    def all_fields_given(self) -> "RiskRulesUpdate":
        missing = set(RiskRules.model_fields) - self.model_fields_set
        if missing:
            raise ValueError(f"missing fields: {', '.join(sorted(missing))}")
        return self


@dataclass(frozen=True)
class AccountSnapshot:
    """What the Portfolio Service tells us before an order is checked."""

    cash: Decimal  # free quote balance (USDT)
    equity: Decimal  # cash + market value of all positions
    open_positions: int  # number of symbols currently held
    position_quantity: Decimal  # quantity held of the order's symbol


@dataclass(frozen=True)
class Fill:
    """A (simulated) execution of an order."""

    side: OrderSide
    quantity: Decimal
    price: Decimal
    notional: Decimal  # quantity * price
    fee: Decimal

    @property
    def cash_delta(self) -> Decimal:
        """Change to the cash balance: BUY pays notional + fee, SELL receives notional - fee."""
        if self.side is OrderSide.BUY:
            return -(self.notional + self.fee)
        return self.notional - self.fee


class OrderResult(BaseModel):
    """An order as returned by the API and stored in trading-db."""

    id: str
    symbol: str
    side: OrderSide
    quantity: Decimal
    status: OrderStatus
    fill_price: Decimal | None = None
    fee: Decimal | None = None
    notional: Decimal | None = None
    stop_loss_price: Decimal | None = None
    reject_reason: RejectReason | None = None
    reject_detail: str | None = None
    signal_id: str | None = None
    created_at: datetime
