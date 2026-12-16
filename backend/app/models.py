from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import JSON, CheckConstraint, DateTime, Float, ForeignKey, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utcnow():
    return datetime.now(timezone.utc)


def as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("balance_cents >= 0"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    balance_cents: Mapped[int] = mapped_column(Integer, default=1_000_000)


class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    sport: Mapped[str] = mapped_column(String(20), default="NFL")
    away_team: Mapped[str] = mapped_column(String(60))
    away_abbr: Mapped[str] = mapped_column(String(4))
    away_color: Mapped[str] = mapped_column(String(7))
    home_team: Mapped[str] = mapped_column(String(60))
    home_abbr: Mapped[str] = mapped_column(String(4))
    home_color: Mapped[str] = mapped_column(String(7))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), default="scheduled")
    away_score: Mapped[int | None]
    home_score: Mapped[int | None]
    outcomes: Mapped[list["Outcome"]] = relationship(back_populates="event", order_by="Outcome.id", lazy="selectin")
    feed: Mapped["EventFeed | None"] = relationship(back_populates="event", lazy="selectin")
    schedule: Mapped["EventSchedule | None"] = relationship(lazy="selectin")
    prediction: Mapped["EventPrediction | None"] = relationship(lazy="selectin", cascade="all, delete-orphan", single_parent=True)
    context: Mapped["EventContext | None"] = relationship(lazy="selectin", cascade="all, delete-orphan", single_parent=True)
    moneyline: Mapped["DraftKingsMoneyline | None"] = relationship(lazy="selectin", cascade="all, delete-orphan", single_parent=True)

    @property
    def source(self) -> str:
        return "nflverse" if self.feed and self.feed.external_id.startswith("nflverse:") else "legacy" if self.feed else "demo"

    @property
    def status_detail(self) -> str | None:
        return self.feed.status_detail if self.feed else None

    @property
    def scores_updated_at(self) -> datetime | None:
        return self.feed.synced_at if self.feed else None

    @property
    def board_outcomes(self) -> list["Outcome"]:
        if not self.feed:
            return self.outcomes
        if self.source == "nflverse" and self.moneyline and as_utc(self.starts_at) == as_utc(self.moneyline.kickoff_at):
            return [outcome for outcome in self.outcomes if outcome.market == "moneyline"]
        return []


class EventFeed(Base):
    """Additive metadata table keeps existing games, bets, and balances intact."""
    __tablename__ = "event_feeds"

    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), primary_key=True)
    external_id: Mapped[str] = mapped_column(String(40), unique=True)
    status_detail: Mapped[str] = mapped_column(String(160))
    synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    has_started: Mapped[bool] = mapped_column(default=False)
    event: Mapped[Event] = relationship(back_populates="feed")


class EventSchedule(Base):
    """Week metadata is additive, including for databases with existing live bets."""
    __tablename__ = "event_schedules"

    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), primary_key=True)
    season_year: Mapped[int]
    season_type: Mapped[int]
    week_number: Mapped[int]
    label: Mapped[str] = mapped_column(String(80))


class EventPrediction(Base):
    """Additive table: existing databases need no destructive schema alterations."""
    __tablename__ = "event_predictions"

    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), primary_key=True)
    home_probability: Mapped[float] = mapped_column(Float)
    model_version: Mapped[str] = mapped_column(String(40))
    data_through: Mapped[str] = mapped_column(String(10))
    stats_through: Mapped[str | None] = mapped_column(String(10))
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class DraftKingsMoneyline(Base):
    """Provenance for the last pregame DraftKings prices saved on an event."""
    __tablename__ = "draftkings_moneylines"

    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), primary_key=True)
    provider_event_id: Mapped[str] = mapped_column(String(64))
    kickoff_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    book_updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    available: Mapped[bool] = mapped_column(default=True)

    links: Mapped["DraftKingsMoneylineLinks | None"] = relationship(lazy="selectin", cascade="all, delete-orphan", single_parent=True)

    @property
    def expires_at(self) -> datetime:
        # Allow one 5-minute schedule poll plus some slack after a two-hour price refresh.
        return as_utc(self.checked_at) + timedelta(minutes=135)


class DraftKingsMoneylineLinks(Base):
    """Provider outcome IDs for the current price snapshot."""
    __tablename__ = "draftkings_moneyline_links"

    event_id: Mapped[int] = mapped_column(ForeignKey("draftkings_moneylines.event_id"), primary_key=True)
    home_id: Mapped[str | None] = mapped_column(String(64))
    away_id: Mapped[str | None] = mapped_column(String(64))


class EventContext(Base):
    """Current pregame facts; table is additive for existing SQLite databases."""
    __tablename__ = "event_contexts"

    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), primary_key=True)
    home_qb_name: Mapped[str | None] = mapped_column(String(100))
    away_qb_name: Mapped[str | None] = mapped_column(String(100))
    injury_reports_available: Mapped[bool] = mapped_column(default=False)
    stadium: Mapped[str | None] = mapped_column(String(120))
    roof: Mapped[str | None] = mapped_column(String(24))
    weather_temp_f: Mapped[int | None]
    weather_wind_mph: Mapped[int | None]
    weather_precip_pct: Mapped[int | None]
    weather_summary: Mapped[str | None] = mapped_column(String(100))
    weather_fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    weather_forecast_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class WeatherSnapshot(Base):
    """Forecast as fetched before kickoff, retained for later point-in-time evaluation."""
    __tablename__ = "weather_snapshots"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), index=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    forecast_for: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    temperature_f: Mapped[int]
    wind_mph: Mapped[int]
    precipitation_pct: Mapped[int | None]
    summary: Mapped[str] = mapped_column(String(100))
    source_url: Mapped[str] = mapped_column(String(255))


class ForecastComparison(Base):
    """Latest paired forecast observed in the evaluation window for each scheduled kickoff."""
    __tablename__ = "forecast_comparisons"

    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), primary_key=True)
    kickoff_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    inputs: Mapped[dict] = mapped_column(JSON)
    predictions: Mapped[dict] = mapped_column(JSON)


class BetModelSnapshot(Base):
    __tablename__ = "bet_model_snapshots"

    bet_id: Mapped[int] = mapped_column(ForeignKey("bets.id"), primary_key=True)
    model_version: Mapped[str] = mapped_column(String(40))
    probability: Mapped[float] = mapped_column(Float)
    data_through: Mapped[str] = mapped_column(String(10))


class Outcome(Base):
    __tablename__ = "outcomes"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), index=True)
    market: Mapped[str] = mapped_column(String(20))
    side: Mapped[str] = mapped_column(String(10))
    label: Mapped[str] = mapped_column(String(80))
    line: Mapped[Decimal | None] = mapped_column(Numeric(6, 1))
    odds: Mapped[int]
    event: Mapped[Event] = relationship(back_populates="outcomes")


class Bet(Base):
    __tablename__ = "bets"
    __table_args__ = (
        UniqueConstraint("user_id", "request_id"),
        CheckConstraint("stake_cents > 0"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), index=True)
    outcome_id: Mapped[int] = mapped_column(ForeignKey("outcomes.id"))
    request_id: Mapped[str] = mapped_column(String(36))
    market: Mapped[str] = mapped_column(String(20))
    side: Mapped[str] = mapped_column(String(10))
    label: Mapped[str] = mapped_column(String(80))
    line: Mapped[Decimal | None] = mapped_column(Numeric(6, 1))
    odds: Mapped[int]
    stake_cents: Mapped[int]
    potential_return_cents: Mapped[int]
    return_cents: Mapped[int] = mapped_column(default=0)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    event: Mapped[Event] = relationship(lazy="selectin")


class Parlay(Base):
    __tablename__ = "parlays"
    __table_args__ = (UniqueConstraint("user_id", "request_id"), CheckConstraint("stake_cents > 0"))

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    request_id: Mapped[str] = mapped_column(String(36))
    stake_cents: Mapped[int]
    decimal_odds: Mapped[Decimal] = mapped_column(Numeric(24, 12))
    potential_return_cents: Mapped[int]
    adjusted_return_cents: Mapped[int]
    return_cents: Mapped[int] = mapped_column(default=0)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    legs: Mapped[list["ParlayLeg"]] = relationship(order_by="ParlayLeg.position", lazy="selectin", cascade="all, delete-orphan")


class ParlayLeg(Base):
    __tablename__ = "parlay_legs"
    __table_args__ = (UniqueConstraint("parlay_id", "event_id"), UniqueConstraint("parlay_id", "position"))

    id: Mapped[int] = mapped_column(primary_key=True)
    parlay_id: Mapped[int] = mapped_column(ForeignKey("parlays.id"), index=True)
    position: Mapped[int]
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), index=True)
    outcome_id: Mapped[int] = mapped_column(ForeignKey("outcomes.id"))
    market: Mapped[str] = mapped_column(String(20))
    side: Mapped[str] = mapped_column(String(10))
    label: Mapped[str] = mapped_column(String(80))
    line: Mapped[Decimal | None] = mapped_column(Numeric(6, 1))
    odds: Mapped[int]
    status: Mapped[str] = mapped_column(String(20), default="pending")
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    model_version: Mapped[str | None] = mapped_column(String(40))
    probability: Mapped[float | None] = mapped_column(Float)
    data_through: Mapped[str | None] = mapped_column(String(10))
    event: Mapped[Event] = relationship(lazy="selectin")
