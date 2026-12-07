"""Order placement: fetch price + account, decide, record, store, publish."""

import asyncio
import logging
import uuid
from datetime import UTC, datetime

from prometheus_client import Counter

from app.clients import DependencyUnavailable, MarketDataClient, PortfolioClient
from app.domain.broker import BrokerAdapter
from app.domain.events import build_order_event
from app.domain.execution import process_order, reject_order
from app.domain.models import OrderRequest, OrderResult, OrderStatus, RejectReason
from app.publisher import EventPublisher
from app.store import OrderStore, RiskRulesStore

log = logging.getLogger(__name__)

ORDERS_TOTAL = Counter("atb_orders_total", "Orders processed", ["side", "status"])


class TradingService:
    def __init__(
        self,
        *,
        market: MarketDataClient,
        portfolio: PortfolioClient,
        broker: BrokerAdapter,
        publisher: EventPublisher,
        orders: OrderStore,
        rules: RiskRulesStore,
    ):
        self.market = market
        self.portfolio = portfolio
        self.broker = broker
        self.publisher = publisher
        self.orders = orders
        self.rules = rules

    async def place_order(self, order: OrderRequest, request_id: str | None = None) -> OrderResult:
        result = await self._decide(str(uuid.uuid4()), order, datetime.now(UTC), request_id)
        result = self.orders.add(result)
        ORDERS_TOTAL.labels(side=result.side, status=result.status).inc()
        log.info(
            "order %s",
            result.status,
            extra={
                "request_id": request_id,
                "order_id": result.id,
                "symbol": result.symbol,
                "side": result.side,
                "quantity": str(result.quantity),
                "reject_reason": result.reject_reason,
            },
        )
        try:
            await self.publisher.publish(build_order_event(result, request_id))
        except Exception:
            # Notifications are best-effort: a broken publisher must never fail a trade.
            log.exception("failed to publish event for order %s", result.id, extra={"request_id": request_id})
        return result

    async def _decide(
        self, order_id: str, order: OrderRequest, now: datetime, request_id: str | None
    ) -> OrderResult:
        price, account = await asyncio.gather(
            self.market.get_price(order.symbol, request_id),
            self.portfolio.get_account(order.symbol, request_id),
            return_exceptions=True,
        )
        for outcome in (price, account):
            if isinstance(outcome, DependencyUnavailable):
                return reject_order(order_id, order, RejectReason.DEPENDENCY_UNAVAILABLE, str(outcome), now)
            if isinstance(outcome, BaseException):
                raise outcome

        result = process_order(
            order_id=order_id,
            order=order,
            market_price=price,
            account=account,
            rules=self.rules.get(),
            broker=self.broker,
            now=now,
        )
        if result.status is OrderStatus.FILLED:
            try:
                await self.portfolio.record_trade(result, request_id)
            except DependencyUnavailable as exc:
                # Paper fill: nothing happened on an exchange, so rejecting keeps both books consistent.
                return reject_order(
                    order_id, order, RejectReason.DEPENDENCY_UNAVAILABLE, f"fill not recorded: {exc}", now
                )
        return result
