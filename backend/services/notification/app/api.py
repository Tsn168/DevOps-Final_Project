"""REST endpoints of the Notification Service (README §3.6)."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.db import get_session
from app.repository import (
    get_or_create_settings,
    list_notifications,
    update_settings,
)
from app.schemas import (
    HealthOut,
    NotificationOut,
    PipelineResult,
    SettingsOut,
    SettingsUpdate,
)
from app.service import (
    ChatNotConfiguredError,
    DeliveryFailedError,
    send_pipeline,
    send_test,
)
from app.telegram import TelegramSender

router = APIRouter()


def get_telegram(request: Request) -> TelegramSender:
    return request.app.state.telegram


SessionDep = Annotated[Session, Depends(get_session)]
TelegramDep = Annotated[TelegramSender, Depends(get_telegram)]


@router.get("/health", response_model=HealthOut, tags=["ops"])
def health() -> HealthOut:
    return HealthOut()


@router.get("/notifications", response_model=list[NotificationOut], tags=["notifications"])
def get_notifications(
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
) -> list[NotificationOut]:
    return [NotificationOut.model_validate(n) for n in list_notifications(session, limit=limit)]


@router.get("/settings", response_model=SettingsOut, tags=["settings"])
def get_settings(session: SessionDep) -> SettingsOut:
    return SettingsOut.model_validate(get_or_create_settings(session))


@router.put("/settings", response_model=SettingsOut, tags=["settings"])
def put_settings(body: SettingsUpdate, session: SessionDep) -> SettingsOut:
    return SettingsOut.model_validate(update_settings(session, body))


@router.post(
    "/notifications/test",
    response_model=NotificationOut,
    tags=["notifications"],
    responses={
        422: {"description": "Telegram chat ID not configured"},
        502: {"description": "Telegram delivery failed"},
    },
)
async def post_test(
    session: SessionDep,
    telegram: TelegramDep,
) -> NotificationOut:
    settings = get_or_create_settings(session)
    try:
        return NotificationOut.model_validate(await send_test(session, settings=settings, telegram=telegram))
    except ChatNotConfiguredError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    except DeliveryFailedError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Telegram delivery failed",
        ) from exc


@router.post(
    "/notifications/pipeline",
    response_model=NotificationOut,
    tags=["notifications"],
    responses={
        422: {"description": "Telegram chat ID not configured"},
        502: {"description": "Telegram delivery failed"},
    },
)
async def post_pipeline(
    result: PipelineResult,
    session: SessionDep,
    telegram: TelegramDep,
) -> NotificationOut:
    settings = get_or_create_settings(session)
    try:
        return NotificationOut.model_validate(
            await send_pipeline(session, result, settings=settings, telegram=telegram)
        )
    except ChatNotConfiguredError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    except DeliveryFailedError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Telegram delivery failed",
        ) from exc
