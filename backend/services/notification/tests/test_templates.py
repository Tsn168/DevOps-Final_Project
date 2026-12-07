from decimal import Decimal

import pytest

from app.portfolio import PerformanceSummary
from app.schemas import IncomingEvent, PipelineResult
from app.templates import (
    daily_summary_message,
    event_message,
    format_money,
    format_quantity,
    order_filled_message,
    order_rejected_message,
    pipeline_message,
    strategy_signal_message,
)
from tests.conftest import order_event, signal_event


def parse(event: dict) -> IncomingEvent:
    return IncomingEvent.model_validate(event)


def test_quantity_keeps_precision_without_trailing_zeros():
    assert format_quantity("0.01000000") == "0.01"
    assert format_quantity("1.50000000") == "1.5"
    assert format_quantity("1000") == "1000"


def test_money_uses_two_decimals_and_thousands_separators():
    assert format_money("97250.00000000") == "97,250.00"
    assert format_money(None) == "—"
    assert format_money("0.97250000") == "0.97"


def test_order_filled_buy_and_sell():
    assert order_filled_message(parse(order_event())) == ("🟢 BUY 0.01 BTC/USDT @ 97,250.00 (fee 0.97)")
    sell = order_event(side="SELL", quantity="0.5", fill_price="98100.00", fee="0.98")
    assert order_filled_message(parse(sell)) == "🔴 SELL 0.5 BTC/USDT @ 98,100.00 (fee 0.98)"


def test_order_filled_without_price_falls_back_to_dash():
    event = order_event(fill_price=None, fee=None)
    assert order_filled_message(parse(event)) == "🟢 BUY 0.01 BTC/USDT @ — (fee —)"


def test_order_rejected():
    event = order_event(
        "order.rejected", status="REJECTED", fill_price=None, reject_reason="MAX_POSITION_EXCEEDED"
    )
    assert order_rejected_message(parse(event)) == ("⚠️ BUY 0.01 BTC/USDT rejected: MAX_POSITION_EXCEEDED")


def test_order_rejected_without_reason_is_unknown():
    event = order_event("order.rejected", status="REJECTED", fill_price=None)
    assert "rejected: UNKNOWN" in order_rejected_message(parse(event))


def test_strategy_signal():
    assert strategy_signal_message(parse(signal_event())) == "📈 BTC/USDT BUY @ 97,250.12"


def test_event_message_dispatch_and_unknown_type():
    assert event_message(parse(signal_event(signal="SELL"))).startswith("📈 BTC/USDT SELL")
    with pytest.raises(ValueError):
        event_message(parse({"event_id": "x", "event_type": "nope", "occurred_at": "2026-01-01T00:00:00Z"}))


def test_event_message_requires_its_payload():
    with pytest.raises(ValueError):
        event_message(
            parse({"event_id": "x", "event_type": "order.filled", "occurred_at": "2026-01-01T00:00:00Z"})
        )
    with pytest.raises(ValueError):
        event_message(
            parse({"event_id": "x", "event_type": "strategy.signal", "occurred_at": "2026-01-01T00:00:00Z"})
        )


def test_pipeline_message_success_and_failure():
    ok = PipelineResult(job="atb-main", build="42", status="success", url="https://jenkins/42")
    assert pipeline_message(ok) == "✅ Pipeline atb-main #42 success — https://jenkins/42"
    failed = PipelineResult(job="atb-main", build="43", status="failure")
    assert pipeline_message(failed) == "❌ Pipeline atb-main #43 failure"


def test_daily_summary_message():
    performance = PerformanceSummary(
        equity="10123.45", realized_pnl="12.34", unrealized_pnl="5.67", win_rate=62.5
    )
    assert daily_summary_message(performance) == (
        "📊 Daily summary — equity 10,123.45 USDT · realized PnL 12.34 · unrealized PnL 5.67 · win rate 62.5%"
    )


def test_daily_summary_without_data():
    assert daily_summary_message(PerformanceSummary()) == "📊 Daily summary — no data yet"


def test_daily_summary_partial_fields():
    message = daily_summary_message(PerformanceSummary(equity="100"))
    assert message == "📊 Daily summary — equity 100.00 USDT"
    assert format_money(str(Decimal("1.005"))) == "1.00"
