"""API request / response models (contract mirrored in docs/api/portfolio.openapi.yaml)."""

import re
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PlainSerializer,
    field_serializer,
    field_validator,
    model_validator,
)

PLACES = Decimal("0.00000001")
# Numeric(24, 8): 16 digits before the point, 8 after.
MAX_MONEY = Decimal(10) ** 16 - PLACES


def format_money(value: Decimal) -> str:
    """Decimal -> JSON string with exactly 8 decimal places.

    `f"{v:.8f}"` rounds with the context default (ROUND_HALF_EVEN), which would
    disagree with `repository.q8` (ROUND_HALF_UP) on a 9th decimal of 5. Rounding
    explicitly keeps /positions and /performance in agreement.
    """
    try:
        return f"{value.quantize(PLACES, rounding=ROUND_HALF_UP):f}"
    except (InvalidOperation, ValueError):
        # Only reachable for an aggregate too large to quantise; `.8f` still
        # yields exactly 8 decimal places, which the contract promises.
        return f"{value:.8f}"


# Decimal -> JSON string with exactly 8 decimal places (no float round-tripping).
Money = Annotated[Decimal, PlainSerializer(format_money, return_type=str)]

SYMBOL_PATTERN = r"^[A-Z0-9]{2,10}/[A-Z0-9]{2,10}$"


def utc_iso(value: datetime) -> str:
    """RFC 3339 with an explicit offset. SQLite returns naive datetimes; treat those as UTC."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).isoformat()


class TimestampedOut(BaseModel):
    """Shared `updated_at`/`created_at` serialisation for every response model."""

    @field_serializer("updated_at", "created_at", check_fields=False)
    def _timestamp(self, value: datetime) -> str:
        return utc_iso(value)


class BalanceOut(TimestampedOut):
    model_config = ConfigDict(from_attributes=True)

    currency: str
    cash: Money
    updated_at: datetime


class PositionOut(BaseModel):
    symbol: str
    quantity: Money
    avg_entry_price: Money
    mark_price: Money
    unrealized_pnl: Money
    realized_pnl: Money
    mark_price_source: Literal["market_data", "fallback"]


class TradeOut(TimestampedOut):
    model_config = ConfigDict(from_attributes=True)

    id: str
    order_id: str
    symbol: str
    side: Literal["BUY", "SELL"]
    quantity: Money
    price: Money
    fee: Money
    created_at: datetime

    @field_validator("id", mode="before")
    @classmethod
    def id_as_string(cls, value: object) -> str:
        return str(value)


class TradeRequest(BaseModel):
    """Body of POST /trades (sent by the Trading Service)."""

    model_config = ConfigDict(extra="forbid")

    order_id: str = Field(min_length=1, max_length=64)
    symbol: str
    side: Literal["BUY", "SELL"]
    quantity: Decimal = Field(gt=0, max_digits=20, decimal_places=8)
    price: Decimal = Field(gt=0, max_digits=20, decimal_places=8)
    fee: Decimal = Field(ge=0, max_digits=20, decimal_places=8)

    @model_validator(mode="after")
    def _notional_fits_the_money_column(self) -> "TradeRequest":
        # Each factor is individually capped at 10^20 by max_digits, so their
        # product can reach 10^40 and overflow both Numeric(24, 8) and the
        # Decimal context. Reject it here, where the answer is a clean 422,
        # instead of letting it reach the ledger math.
        if self.quantity * self.price + self.fee > MAX_MONEY:
            raise ValueError(f"quantity * price + fee exceeds the {MAX_MONEY} that a money column stores")
        return self

    @field_validator("symbol")
    @classmethod
    def normalize_symbol(cls, value: str) -> str:
        normalized = value.strip().upper()
        if not re.fullmatch(SYMBOL_PATTERN, normalized):
            raise ValueError("symbol must look like BTC/USDT")
        return normalized


class PerformanceOut(TimestampedOut):
    """Equity and PnL snapshot. `today_realized_pnl` is the realised PnL of fills
    closed today (UTC); it is a subset of the lifetime `realized_pnl`."""

    equity: Money
    realized_pnl: Money
    today_realized_pnl: Money
    unrealized_pnl: Money
    # Percentage 0..100 of closed SELL trades with a profit (frontend + Telegram show "62.5%").
    win_rate: float
    starting_balance: Money
    trades_count: int
    mark_price_source: Literal["market_data", "fallback"]
    updated_at: datetime


class ResetOut(BaseModel):
    status: Literal["reset"] = "reset"


class HealthOut(BaseModel):
    status: str = "ok"
    service: str = "portfolio"
