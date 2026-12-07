"""REST endpoints (contract: docs/api/trading.openapi.yaml)."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.domain.models import OrderRequest, OrderResult, OrderStatus, RiskRules, RiskRulesUpdate
from app.logging import get_request_id
from app.service import TradingService

router = APIRouter()


def get_service(request: Request) -> TradingService:
    return request.app.state.service


Service = Annotated[TradingService, Depends(get_service)]


@router.get("/health")
def health(service: Service) -> dict[str, str]:
    if not service.orders.ping():
        raise HTTPException(status_code=503, detail="database unreachable")
    return {"status": "ok"}


@router.post("/orders", status_code=status.HTTP_201_CREATED)
async def place_order(order: OrderRequest, request: Request, service: Service) -> OrderResult:
    """Risk or dependency failures are not HTTP errors: the order comes back REJECTED with a reason."""
    return await service.place_order(order, request_id=get_request_id(request))


@router.get("/orders")
def list_orders(
    service: Service,
    status: OrderStatus | None = None,
    symbol: str | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[OrderResult]:
    return service.orders.list(status=status, symbol=symbol, limit=limit)


@router.get("/orders/{order_id}")
def get_order(order_id: str, service: Service) -> OrderResult:
    order = service.orders.get(order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="order not found")
    return order


@router.get("/risk-rules")
def get_risk_rules(service: Service) -> RiskRules:
    return service.rules.get()


@router.put("/risk-rules")
def update_risk_rules(rules: RiskRulesUpdate, service: Service) -> RiskRules:
    return service.rules.set(RiskRules.model_validate(rules.model_dump()))
