"""API request / response models (contract mirrored in docs/api/strategy.openapi.yaml)."""

import re
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, field_validator

from app.domain.engine import SignalType

# Decimal -> JSON string with the exact digits (no float rounding).
Money = Annotated[Decimal, PlainSerializer(lambda v: format(v, "f"), return_type=str)]

SYMBOL_PATTERN = r"^[A-Z0-9]{2,15}/[A-Z0-9]{2,15}$"


class StrategyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    symbol: str
    enabled: bool
    params: dict[str, Any]


class StrategyUpdate(BaseModel):
    """Body of PUT /strategies/{id}; every field is optional."""

    model_config = ConfigDict(extra="forbid")

    symbol: str | None = None
    enabled: bool | None = None
    params: dict[str, Any] | None = None

    @field_validator("symbol")
    @classmethod
    def normalize_symbol(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().upper()
        if not re.fullmatch(SYMBOL_PATTERN, normalized):
            raise ValueError("symbol must look like BTC/USDT")
        return normalized


class SignalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    strategy_id: str
    symbol: str
    signal: SignalType
    price: Money
    indicators: dict[str, str] = Field(default_factory=dict)
    created_at: datetime


class HealthOut(BaseModel):
    status: str = "ok"
    service: str = "strategy"
