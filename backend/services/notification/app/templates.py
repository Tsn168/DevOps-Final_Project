"""Telegram message templates (see docs/events/order-events.md for examples)."""

from decimal import Decimal

from app.portfolio import PerformanceSummary
from app.schemas import IncomingEvent, PipelineResult

TEST_MESSAGE = "🔔 Test message from the Autonomous Trading Bot."


def format_quantity(value: str) -> str:
    """0.01000000 -> 0.01 (keeps crypto precision, drops noise)."""
    return format(Decimal(value).normalize(), "f")


def format_money(value: str | None) -> str:
    if value is None:
        return "—"
    return f"{Decimal(value):,.2f}"


def order_filled_message(event: IncomingEvent) -> str:
    order = event.order
    if order is None:
        raise ValueError("order.filled event without an order body")
    icon = "🟢" if order.side == "BUY" else "🔴"
    return (
        f"{icon} {order.side} {format_quantity(order.quantity)} {order.symbol} "
        f"@ {format_money(order.fill_price)} (fee {format_money(order.fee)})"
    )


def order_rejected_message(event: IncomingEvent) -> str:
    order = event.order
    if order is None:
        raise ValueError("order.rejected event without an order body")
    return (
        f"⚠️ {order.side} {format_quantity(order.quantity)} {order.symbol} "
        f"rejected: {order.reject_reason or 'UNKNOWN'}"
    )


def strategy_signal_message(event: IncomingEvent) -> str:
    signal = event.signal
    if signal is None:
        raise ValueError("strategy.signal event without a signal body")
    return f"📈 {signal.symbol} {signal.signal} @ {format_money(signal.price)}"


def event_message(event: IncomingEvent) -> str:
    builders = {
        "order.filled": order_filled_message,
        "order.rejected": order_rejected_message,
        "strategy.signal": strategy_signal_message,
    }
    builder = builders.get(event.event_type)
    if builder is None:
        raise ValueError(f"unsupported event type: {event.event_type}")
    return builder(event)


def pipeline_message(result: PipelineResult) -> str:
    icon = "✅" if result.status.lower() == "success" else "❌"
    message = f"{icon} Pipeline {result.job} #{result.build} {result.status}"
    return f"{message} — {result.url}" if result.url else message


def daily_summary_message(performance: PerformanceSummary) -> str:
    parts = []
    if performance.equity is not None:
        parts.append(f"equity {format_money(performance.equity)} USDT")
    if performance.realized_pnl is not None:
        parts.append(f"realized PnL {format_money(performance.realized_pnl)}")
    if performance.unrealized_pnl is not None:
        parts.append(f"unrealized PnL {format_money(performance.unrealized_pnl)}")
    if performance.win_rate is not None:
        parts.append(f"win rate {performance.win_rate:g}%")
    return "📊 Daily summary — " + (" · ".join(parts) if parts else "no data yet")
