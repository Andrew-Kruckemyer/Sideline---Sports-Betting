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


class PredictionOut(ORMModel):
    home_probability: float
    model_version: str
    data_through: str
    stats_through: str | None
    generated_at: datetime

    @field_validator("generated_at")
    @classmethod
    def utc_generated(cls, value):
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


class ContextOut(ORMModel):
    home_qb_name: str | None
    away_qb_name: str | None
    injury_reports_available: bool
    stadium: str | None
    roof: str | None
    weather_temp_f: int | None
    weather_wind_mph: int | None
    weather_precip_pct: int | None
    weather_summary: str | None
    weather_fetched_at: datetime | None
    weather_forecast_for: datetime | None

    @field_validator("weather_fetched_at", "weather_forecast_for")
    @classmethod
    def utc_weather(cls, value):
        return value.replace(tzinfo=timezone.utc) if value and value.tzinfo is None else value


class MoneylineLinksOut(ORMModel):
    home_id: str | None
    away_id: str | None


class MoneylineOut(ORMModel):
    checked_at: datetime
    book_updated_at: datetime
    expires_at: datetime
    available: bool
    links: MoneylineLinksOut | None = None

    @field_validator("checked_at", "book_updated_at")
    @classmethod
    def utc_prices(cls, value):
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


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
    outcomes: list[OutcomeOut] = Field(validation_alias="board_outcomes")
    source: Literal["demo", "nflverse", "legacy"]
    status_detail: str | None
    scores_updated_at: datetime | None
    schedule: ScheduleOut | None
    prediction: PredictionOut | None
    context: ContextOut | None
    moneyline: MoneylineOut | None

    @field_validator("starts_at", "scores_updated_at")
    @classmethod
    def utc_start(cls, value):
        return value.replace(tzinfo=timezone.utc) if value and value.tzinfo is None else value


class WagerIn(BaseModel):
    outcome_id: int = Field(gt=0)
    # Decimal input prevents floating point money errors. No fractions of a cent.
    stake: Decimal = Field(gt=0, le=1_000_000, decimal_places=2, allow_inf_nan=False)
    expected_odds: int | None = None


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


class ParlaySelectionIn(BaseModel):
    outcome_id: int = Field(gt=0)
    expected_odds: int


class ParlayWagerIn(BaseModel):
    legs: list[ParlaySelectionIn] = Field(min_length=2, max_length=10)
    stake: Decimal = Field(gt=0, le=1_000_000, decimal_places=2, allow_inf_nan=False)


class PlaceParlayIn(ParlayWagerIn):
    request_id: UUID


class ParlayQuoteOut(QuoteOut):
    decimal_odds: Decimal
    legs_count: int


class ParlayLegOut(ORMModel):
    id: int
    event_id: int
    outcome_id: int
    market: str
    side: str
    label: str
    line: Decimal | None
    odds: int
    status: str
    model_version: str | None
    probability: float | None
    data_through: str | None
    event: EventOut


class ParlayOut(ORMModel):
    id: int
    stake_cents: int
    decimal_odds: Decimal
    potential_return_cents: int
    adjusted_return_cents: int
    return_cents: int
    status: str
    created_at: datetime
    settled_at: datetime | None
    legs: list[ParlayLegOut]

    @field_validator("created_at", "settled_at")
    @classmethod
    def utc_dates(cls, value):
        return value.replace(tzinfo=timezone.utc) if value and value.tzinfo is None else value
