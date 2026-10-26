from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utcnow():
    return datetime.now(timezone.utc)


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

    @property
    def source(self) -> str:
        return "espn" if self.feed else "demo"

    @property
    def status_detail(self) -> str | None:
        return self.feed.status_detail if self.feed else None

    @property
    def scores_updated_at(self) -> datetime | None:
        return self.feed.synced_at if self.feed else None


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
