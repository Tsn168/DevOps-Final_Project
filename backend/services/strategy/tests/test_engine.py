from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.domain.engine import (
    InsufficientDataError,
    SignalType,
    StrategyParams,
    evaluate,
)
from tests.conftest import BUY_CANDLES, HOLD_CANDLES, SELL_CANDLES, candles_from


class TestCrossover:
    def test_fast_crossing_above_slow_is_buy(self):
        result = evaluate(BUY_CANDLES, StrategyParams())
        assert result.signal is SignalType.BUY
        assert result.price == Decimal(110)

    def test_fast_crossing_below_slow_is_sell(self):
        result = evaluate(SELL_CANDLES, StrategyParams())
        assert result.signal is SignalType.SELL
        assert result.price == Decimal(90)

    def test_flat_market_is_hold(self):
        result = evaluate(HOLD_CANDLES, StrategyParams())
        assert result.signal is SignalType.HOLD

    def test_indicators_are_reported(self):
        result = evaluate(BUY_CANDLES, StrategyParams(sma_fast=9, sma_slow=21))
        assert result.indicators["sma_fast"] > result.indicators["sma_slow"]
        assert "rsi" not in result.indicators

    def test_too_few_candles_raises(self):
        with pytest.raises(InsufficientDataError):
            evaluate(candles_from([100] * 10), StrategyParams(sma_fast=9, sma_slow=21))


class TestRsiFilter:
    def test_overbought_rsi_vetoes_a_buy(self):
        # The crossover still happens, but RSI is 100 after a long flat stretch and a jump.
        result = evaluate(BUY_CANDLES, StrategyParams(rsi_period=14))
        assert result.signal is SignalType.HOLD
        assert result.indicators["rsi"] == Decimal(100)

    def test_oversold_rsi_vetoes_a_sell(self):
        result = evaluate(SELL_CANDLES, StrategyParams(rsi_period=14))
        assert result.signal is SignalType.HOLD
        assert result.indicators["rsi"] == Decimal(0)

    def test_hold_stays_hold_and_reports_rsi(self):
        result = evaluate(HOLD_CANDLES, StrategyParams(rsi_period=14))
        assert result.signal is SignalType.HOLD
        assert result.indicators["rsi"] == Decimal(50)


class TestParams:
    def test_slow_period_must_exceed_fast(self):
        with pytest.raises(ValidationError):
            StrategyParams(sma_fast=21, sma_slow=21)

    def test_quantity_must_be_positive(self):
        with pytest.raises(ValidationError):
            StrategyParams(trade_quantity=Decimal(0))

    def test_defaults_match_the_readme_example(self):
        params = StrategyParams()
        assert (params.sma_fast, params.sma_slow) == (9, 21)
        assert params.trade_quantity == Decimal("0.01")
