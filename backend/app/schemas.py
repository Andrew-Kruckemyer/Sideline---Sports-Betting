from datetime import datetime, timezone
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class UserOut(ORMModel):
    id: str
    balance_cents: int


class OutcomeOut(ORMModel):
    id: int
    market: Literal["moneyline", "spread", "total"]
    side: str
    label: str
    line: Decimal | None
    odds: int


class ScheduleOut(ORMModel):
    season_year: int
    season_type: int
    week_number: int
    label: str


class EventOut(ORMModel):
    id: int
    sport: str
    away_team: str
    away_abbr: str
    away_color: str
    home_team: str
    home_abbr: str
    home_color: str
    starts_at: datetime
    status: str
    away_score: int | None
    home_score: int | None
    outcomes: list[OutcomeOut]
    source: Literal["demo", "espn"]
    status_detail: str | None
    scores_updated_at: datetime | None
    schedule: ScheduleOut | None

    @field_validator("starts_at", "scores_updated_at")
    @classmethod
    def utc_start(cls, value):
        return value.replace(tzinfo=timezone.utc) if value and value.tzinfo is None else value


class WagerIn(BaseModel):
    outcome_id: int = Field(gt=0)
    # Decimal input prevents floating point money errors. No fractions of a cent.
    stake: Decimal = Field(gt=0, le=1_000_000, decimal_places=2, allow_inf_nan=False)


class PlaceBetIn(WagerIn):
    request_id: UUID


class QuoteOut(BaseModel):
    stake_cents: int
    profit_cents: int
    potential_return_cents: int
    odds: int


class BetOut(ORMModel):
    id: int
    event_id: int
    outcome_id: int
    market: str
    side: str
    label: str
    line: Decimal | None
    odds: int
    stake_cents: int
    potential_return_cents: int
    return_cents: int
    status: str
    created_at: datetime
    settled_at: datetime | None
    event: EventOut

    @field_validator("created_at", "settled_at")
    @classmethod
    def utc_dates(cls, value):
        return value.replace(tzinfo=timezone.utc) if value and value.tzinfo is None else value


class ScoreIn(BaseModel):
    away_score: int = Field(ge=0, le=100, strict=True)
    home_score: int = Field(ge=0, le=100, strict=True)
