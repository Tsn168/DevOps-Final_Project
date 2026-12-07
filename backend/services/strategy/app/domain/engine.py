"""SMA crossover decision engine with an optional RSI filter (README §3.2)."""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.domain.indicators import rsi_series, sma_series


class SignalType(StrEnum):
    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"


class Candle(BaseModel):
    """One OHLCV bar as served by the Market Data Service."""

    model_config = ConfigDict(extra="ignore")

    timestamp: str
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal


class StrategyParams(BaseModel):
    """Editable strategy parameters (stored as JSON in strategy-db)."""

    model_config = ConfigDict(extra="ignore")

    sma_fast: int = Field(default=9, ge=2, le=200)
    sma_slow: int = Field(default=21, ge=3, le=500)
    rsi_period: int | None = Field(default=None, ge=2, le=100)
    rsi_overbought: Decimal = Field(default=Decimal(70), gt=0, lt=100)
    rsi_oversold: Decimal = Field(default=Decimal(30), gt=0, lt=100)
    trade_quantity: Decimal = Field(default=Decimal("0.01"), gt=0, max_digits=20, decimal_places=8)

    def model_post_init(self, _context: Any) -> None:
        if self.sma_slow <= self.sma_fast:
            raise ValueError("sma_slow must be greater than sma_fast")


class InsufficientDataError(ValueError):
    """Raised when there are not enough candles to compute the crossover."""


@dataclass(frozen=True)
class Evaluation:
    signal: SignalType
    price: Decimal
    indicators: dict[str, Decimal]


def evaluate(candles: list[Candle], params: StrategyParams) -> Evaluation:
    """Decide BUY / SELL / HOLD from the newest candles.

    BUY: SMA(fast) crosses above SMA(slow).
    SELL: SMA(fast) crosses below SMA(slow).
    The optional RSI filter vetoes buys when overbought and sells when oversold.
    """
    closes = [c.close for c in candles]
    if len(closes) < params.sma_slow + 1:
        raise InsufficientDataError(
            f"need at least {params.sma_slow + 1} candles for a crossover, got {len(closes)}"
        )

    fast = sma_series(closes, params.sma_fast)
    slow = sma_series(closes, params.sma_slow)
    fast_prev, fast_now = fast[-2], fast[-1]
    slow_prev, slow_now = slow[-2], slow[-1]
    if fast_prev is None or slow_prev is None or fast_now is None or slow_now is None:
        raise InsufficientDataError(f"need at least {params.sma_slow + 1} candles for a crossover")

    if fast_prev <= slow_prev and fast_now > slow_now:
        signal = SignalType.BUY
    elif fast_prev >= slow_prev and fast_now < slow_now:
        signal = SignalType.SELL
    else:
        signal = SignalType.HOLD

    indicators: dict[str, Decimal] = {"sma_fast": fast_now, "sma_slow": slow_now}

    if params.rsi_period is not None:
        rsi = rsi_series(closes, params.rsi_period)[-1]
        if rsi is not None:
            indicators["rsi"] = rsi
            vetoed = (signal is SignalType.BUY and rsi >= params.rsi_overbought) or (
                signal is SignalType.SELL and rsi <= params.rsi_oversold
            )
            if vetoed:
                signal = SignalType.HOLD

    return Evaluation(signal=signal, price=closes[-1], indicators=indicators)
