from decimal import Decimal

import pytest

from app.domain.indicators import rsi_series, sma_series


def decimals(values: list[int]) -> list[Decimal]:
    return [Decimal(v) for v in values]


class TestSma:
    def test_aligns_with_input_and_skips_the_warmup(self):
        series = sma_series(decimals([1, 2, 3, 4, 5]), 3)
        assert series[:2] == [None, None]
        assert series[2:] == [Decimal(2), Decimal(3), Decimal(4)]

    def test_too_few_values_gives_all_none(self):
        assert sma_series(decimals([1, 2]), 3) == [None, None]

    @pytest.mark.parametrize("period", [0, -1])
    def test_rejects_non_positive_period(self, period):
        with pytest.raises(ValueError):
            sma_series(decimals([1, 2, 3]), period)


class TestRsi:
    def test_all_gains_gives_100(self):
        series = rsi_series(decimals(list(range(1, 20))), period=14)
        assert series[13] is None
        assert series[14:] == [Decimal(100)] * 5

    def test_all_losses_gives_0(self):
        series = rsi_series(decimals(list(range(20, 1, -1))), period=14)
        assert series[-1] == Decimal(0)

    def test_flat_prices_give_50(self):
        series = rsi_series(decimals([100] * 20), period=14)
        assert series[-1] == Decimal(50)

    def test_warmup_is_none(self):
        assert rsi_series(decimals([1, 2, 3]), period=14) == [None, None, None]

    def test_rejects_non_positive_period(self):
        with pytest.raises(ValueError):
            rsi_series(decimals([1, 2, 3]), period=0)
