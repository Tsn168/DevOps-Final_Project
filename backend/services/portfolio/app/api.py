"""REST endpoints of the Portfolio Service (README §3.4, checklist A4)."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app import repository
from app.config import Settings
from app.db import get_session
from app.logging import get_request_id
from app.market import MarketDataClient, MarketDataUnavailable
from app.schemas import (
    BalanceOut,
    HealthOut,
    PerformanceOut,
    PositionOut,
    ResetOut,
    TradeOut,
    TradeRequest,
)
from app.service import collect_marks, refresh_equity_gauge

router = APIRouter()


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_market(request: Request) -> MarketDataClient:
    return request.app.state.market_client


SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
MarketDep = Annotated[MarketDataClient, Depends(get_market)]


@router.get("/health", response_model=HealthOut, tags=["ops"])
def health() -> HealthOut:
    return HealthOut()


@router.get("/balance", response_model=BalanceOut, tags=["balance"])
def get_balance(session: SessionDep, settings: SettingsDep) -> BalanceOut:
    account = repository.ensure_account(session, settings.starting_balance)
    return BalanceOut.model_validate(account)


@router.get(
    "/positions",
    response_model=list[PositionOut],
    tags=["positions"],
    responses={503: {"description": "Market Data unavailable (only with PORTFOLIO_MARKET_DATA_STRICT=true)"}},
)
async def get_positions(
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
    market: MarketDep,
) -> list[PositionOut]:
    positions = repository.list_positions(session)
    if not positions:
        return []
    try:
        marks = await collect_marks(
            positions,
            market,
            request_id=get_request_id(request),
            cache=request.app.state.marks,
            strict=settings.market_data_strict,
        )
    except MarketDataUnavailable as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    refresh_equity_gauge(session, settings, marks.prices)
    return [
        PositionOut(
            symbol=position.symbol,
            quantity=position.quantity,
            avg_entry_price=position.avg_entry_price,
            mark_price=marks.prices[position.symbol],
            unrealized_pnl=repository.q8_display(
                position.quantity * (marks.prices[position.symbol] - position.avg_entry_price)
            ),
            realized_pnl=position.realized_pnl,
            mark_price_source=marks.sources[position.symbol],
        )
        for position in positions
    ]


@router.post(
    "/trades",
    response_model=TradeOut,
    status_code=status.HTTP_201_CREATED,
    tags=["trades"],
    responses={
        200: {"description": "This order_id was already recorded; the existing trade is returned"},
        409: {
            "description": (
                "SELL quantity exceeds the quantity held, or the fill would overflow the money columns"
            )
        },
    },
)
def record_trade(
    request: Request,
    response: Response,
    body: TradeRequest,
    session: SessionDep,
    settings: SettingsDep,
) -> TradeOut:
    try:
        recorded = repository.record_trade(session, body, settings.starting_balance)
    except repository.SellExceedsHoldings as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except repository.AmountOutOfRange as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    refresh_equity_gauge(session, settings, request.app.state.marks)
    if not recorded.created:
        response.status_code = status.HTTP_200_OK
    return TradeOut.model_validate(recorded.trade)


@router.get("/trades", response_model=list[TradeOut], tags=["trades"])
def get_trades(
    session: SessionDep,
    symbol: Annotated[str | None, Query(max_length=32)] = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
) -> list[TradeOut]:
    return [TradeOut.model_validate(t) for t in repository.list_trades(session, symbol=symbol, limit=limit)]


@router.get(
    "/performance",
    response_model=PerformanceOut,
    tags=["performance"],
    responses={503: {"description": "Market Data unavailable (only with PORTFOLIO_MARKET_DATA_STRICT=true)"}},
)
async def get_performance(
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
    market: MarketDep,
) -> PerformanceOut:
    account = repository.ensure_account(session, settings.starting_balance)
    positions = repository.list_positions(session)
    try:
        marks = await collect_marks(
            positions,
            market,
            request_id=get_request_id(request),
            cache=request.app.state.marks,
            strict=settings.market_data_strict,
        )
    except MarketDataUnavailable as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    refresh_equity_gauge(session, settings, marks.prices)
    return PerformanceOut(
        equity=repository.equity(account.cash, positions, marks.prices),
        realized_pnl=repository.realized_total(session),
        today_realized_pnl=repository.realized_today(session),
        unrealized_pnl=repository.unrealized_total(positions, marks.prices),
        win_rate=repository.win_rate(session),
        starting_balance=settings.starting_balance,
        trades_count=repository.count_trades(session),
        mark_price_source=marks.source,
        updated_at=account.updated_at,
    )


@router.post("/reset", response_model=ResetOut, tags=["admin"])
def reset_portfolio(request: Request, session: SessionDep, settings: SettingsDep) -> ResetOut:
    repository.reset_portfolio(session, settings.starting_balance)
    request.app.state.marks.clear()
    refresh_equity_gauge(session, settings)
    return ResetOut()
