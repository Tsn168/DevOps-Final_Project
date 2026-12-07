"""REST endpoints of the Strategy Service (README §3.2)."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.clients import MarketDataSource, OrderPlacer, UpstreamError
from app.config import Settings
from app.db import get_session
from app.domain.engine import InsufficientDataError, StrategyParams
from app.events import EventPublisher
from app.logging import get_request_id
from app.repository import get_strategy, list_signals, list_strategies
from app.schemas import HealthOut, SignalOut, StrategyOut, StrategyUpdate
from app.service import evaluate_strategy

router = APIRouter()


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_market(request: Request) -> MarketDataSource:
    return request.app.state.market_client


def get_order_placer(request: Request) -> OrderPlacer:
    return request.app.state.order_placer


def get_publisher(request: Request) -> EventPublisher:
    return request.app.state.publisher


SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
MarketDep = Annotated[MarketDataSource, Depends(get_market)]
PlacerDep = Annotated[OrderPlacer, Depends(get_order_placer)]
PublisherDep = Annotated[EventPublisher, Depends(get_publisher)]


@router.get("/health", response_model=HealthOut, tags=["ops"])
def health() -> HealthOut:
    return HealthOut()


@router.get("/strategies", response_model=list[StrategyOut], tags=["strategies"])
def get_strategies(session: SessionDep) -> list[StrategyOut]:
    return [StrategyOut.model_validate(s) for s in list_strategies(session)]


@router.put("/strategies/{strategy_id}", response_model=StrategyOut, tags=["strategies"])
def update_strategy(strategy_id: str, body: StrategyUpdate, session: SessionDep) -> StrategyOut:
    strategy = get_strategy(session, strategy_id)
    if strategy is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="strategy not found")

    if body.symbol is not None:
        strategy.symbol = body.symbol
    if body.enabled is not None:
        strategy.enabled = body.enabled
    if body.params is not None:
        merged = {**strategy.params, **body.params}
        try:
            strategy.params = StrategyParams.model_validate(merged).model_dump(mode="json")
        except ValidationError as exc:
            detail = exc.errors()[0]["msg"] if exc.errors() else "invalid params"
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=detail) from exc

    session.commit()
    session.refresh(strategy)
    return StrategyOut.model_validate(strategy)


@router.get("/signals", response_model=list[SignalOut], tags=["signals"])
def get_signals(
    session: SessionDep,
    symbol: Annotated[str | None, Query(max_length=32)] = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
) -> list[SignalOut]:
    return [SignalOut.model_validate(s) for s in list_signals(session, symbol=symbol, limit=limit)]


@router.post(
    "/strategies/{strategy_id}/run",
    response_model=SignalOut,
    tags=["strategies"],
    responses={
        502: {"description": "Market Data returned unusable candles"},
        503: {"description": "Market Data unreachable"},
    },
)
async def run_strategy(
    strategy_id: str,
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
    market: MarketDep,
    order_placer: PlacerDep,
    publisher: PublisherDep,
) -> SignalOut:
    strategy = get_strategy(session, strategy_id)
    if strategy is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="strategy not found")
    try:
        return await evaluate_strategy(
            strategy,
            session=session,
            market=market,
            order_placer=order_placer,
            publisher=publisher,
            settings=settings,
            request_id=get_request_id(request),
        )
    except UpstreamError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Market Data unavailable: {exc}",
        ) from exc
    except InsufficientDataError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
