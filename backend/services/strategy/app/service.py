"""Evaluate one strategy: fetch candles, decide, store the signal, act on it."""

import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.clients import MarketDataSource, OrderPlacer, UpstreamError
from app.config import Settings
from app.domain.engine import SignalType, StrategyParams, evaluate
from app.events import EventPublisher, build_signal_event, to_message
from app.metrics import signals_total
from app.models import Signal, Strategy
from app.repository import add_signal
from app.schemas import SignalOut

logger = logging.getLogger(__name__)


async def evaluate_strategy(
    strategy: Strategy,
    *,
    session: Session,
    market: MarketDataSource,
    order_placer: OrderPlacer,
    publisher: EventPublisher,
    settings: Settings,
    request_id: str | None = None,
) -> SignalOut:
    params = StrategyParams.model_validate(strategy.params)
    candles = await market.get_candles(
        strategy.symbol,
        interval=settings.candle_interval,
        limit=max(params.sma_slow + 2, 50),
        request_id=request_id,
    )
    evaluation = evaluate(candles, params)

    signal = add_signal(
        session,
        Signal(
            id=str(uuid.uuid4()),
            strategy_id=strategy.id,
            symbol=strategy.symbol,
            signal=evaluation.signal.value,
            price=evaluation.price,
            indicators={name: format(value, "f") for name, value in evaluation.indicators.items()},
            created_at=datetime.now(UTC),
        ),
    )
    signals_total.labels(signal=signal.signal).inc()
    out = SignalOut.model_validate(signal)
    logger.info(
        "signal generated",
        extra={"request_id": request_id, "strategy_id": strategy.id, "signal": signal.signal},
    )

    if evaluation.signal is not SignalType.HOLD:
        await _act_on_signal(
            out,
            params=params,
            order_placer=order_placer,
            publisher=publisher,
            request_id=request_id,
        )
    return out


async def _act_on_signal(
    signal: SignalOut,
    *,
    params: StrategyParams,
    order_placer: OrderPlacer,
    publisher: EventPublisher,
    request_id: str | None,
) -> None:
    """Place the order, then publish the event. A failure here never loses the signal."""
    try:
        await order_placer.place_order(
            {
                "symbol": signal.symbol,
                "side": signal.signal.value,
                "quantity": str(params.trade_quantity),
                "signal_id": signal.id,
            },
            request_id=request_id,
        )
    except UpstreamError as exc:
        logger.warning(
            "could not place order for signal %s: %s",
            signal.id,
            exc,
            extra={"request_id": request_id},
        )

    try:
        routing_key, body, message_id = to_message(build_signal_event(signal, request_id))
        await publisher.publish(routing_key, body, message_id)
    except Exception:  # noqa: BLE001 - publishing must never fail the evaluation
        logger.exception("could not publish signal event %s", signal.id)
