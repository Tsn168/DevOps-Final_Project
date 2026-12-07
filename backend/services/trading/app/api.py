"""REST endpoints (contract: docs/api/trading.openapi.yaml)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status

from app.domain.models import OrderRequest, OrderResult, OrderStatus, RiskRules, RiskRulesUpdate
from app.service import TradingService

router = APIRouter()


def get_service(request: Request) -> TradingService:
    return request.app.state.service


Service = Annotated[TradingService, Depends(get_service)]


@router.post("/orders", status_code=status.HTTP_201_CREATED)
async def place_order(
    order: OrderRequest,
    service: Service,
    x_request_id: Annotated[str | None, Header(max_length=128)] = None,
) -> OrderResult:
    """Risk or dependency failures are not HTTP errors: the order comes back REJECTED with a reason."""
    return await service.place_order(order, request_id=x_request_id)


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
