"""Technical indicators, implemented on Decimal so prices never touch float."""

from decimal import Decimal, localcontext

# Extra precision during intermediate arithmetic; results are quantised by callers.
_PRECISION = 28


def sma_series(values: list[Decimal], period: int) -> list[Decimal | None]:
    """Simple moving average aligned with `values`; None until enough data."""
    if period <= 0:
        raise ValueError("period must be positive")
    series: list[Decimal | None] = [None] * len(values)
    if len(values) < period:
        return series
    with localcontext() as ctx:
        ctx.prec = _PRECISION
        window = sum(values[:period], Decimal(0))
        series[period - 1] = window / period
        for i in range(period, len(values)):
            window += values[i] - values[i - period]
            series[i] = window / period
    return series


def rsi_series(values: list[Decimal], period: int = 14) -> list[Decimal | None]:
    """Wilder's RSI aligned with `values`; None until `period + 1` prices exist."""
    if period <= 0:
        raise ValueError("period must be positive")
    series: list[Decimal | None] = [None] * len(values)
    if len(values) < period + 1:
        return series

    deltas = [values[i] - values[i - 1] for i in range(1, len(values))]
    gains = [d if d > 0 else Decimal(0) for d in deltas]
    losses = [-d if d < 0 else Decimal(0) for d in deltas]

    with localcontext() as ctx:
        ctx.prec = _PRECISION
        avg_gain = sum(gains[:period], Decimal(0)) / period
        avg_loss = sum(losses[:period], Decimal(0)) / period
        series[period] = _rsi_value(avg_gain, avg_loss)

        for i in range(period, len(deltas)):
            avg_gain = (avg_gain * (period - 1) + gains[i]) / period
            avg_loss = (avg_loss * (period - 1) + losses[i]) / period
            series[i + 1] = _rsi_value(avg_gain, avg_loss)
    return series


def _rsi_value(avg_gain: Decimal, avg_loss: Decimal) -> Decimal:
    if avg_loss == 0:
        return Decimal(100) if avg_gain > 0 else Decimal(50)
    rs = avg_gain / avg_loss
    return Decimal(100) - (Decimal(100) / (Decimal(1) + rs))
