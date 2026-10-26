"""ESPN schedule/score adapter. No provider odds are imported or implied."""
import asyncio
import logging
import os
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..models import Event, EventFeed, EventSchedule, Outcome, utcnow
from .betting import settle_event

logger = logging.getLogger(__name__)
ESPN_BASE = "https://site.api.espn.com/apis/site/v2/sports/football/nfl"
POLL_SECONDS = 60
SCHEDULE_REFRESH_SECONDS = 180


def data_mode() -> str:
    mode = os.getenv("NFL_DATA_MODE", "live").lower()
    if mode not in {"live", "demo"}:
        raise ValueError("NFL_DATA_MODE must be live or demo")
    return mode


@dataclass(frozen=True)
class NFLWeek:
    season_year: int
    season_type: int
    week_number: int
    label: str


@dataclass(frozen=True)
class NFLGame:
    external_id: str
    starts_at: datetime
    away_team: str
    away_abbr: str
    away_color: str
    home_team: str
    home_abbr: str
    home_color: str
    status: str
    detail: str
    away_score: int | None
    home_score: int | None
    week: NFLWeek | None = None


def parse_game(raw: dict, week: NFLWeek | None = None) -> NFLGame:
    competition = raw["competitions"][0]
    competitors = {item["homeAway"]: item for item in competition["competitors"]}
    away, home = competitors["away"], competitors["home"]
    status = competition.get("status") or raw["status"]
    kind = status["type"]
    name = kind["name"]
    if name in {"STATUS_CANCELED", "STATUS_CANCELLED"}:
        state = "cancelled"
    elif name == "STATUS_POSTPONED":
        state = "postponed"
    elif name in {"STATUS_SUSPENDED", "STATUS_DELAYED"}:
        state = "suspended"
    elif kind.get("completed") is True and kind["state"] == "post" and name.startswith("STATUS_FINAL"):
        state = "final"
    elif kind["state"] == "in":
        state = "live"
    elif name == "STATUS_SCHEDULED" and kind["state"] == "pre":
        state = "scheduled"
    else:
        # Unknown / TBD states are visible but never open for betting.
        state = "unavailable"
    if state == "scheduled" and competition.get("timeValid") is False:
        state = "unavailable"
    starts = datetime.fromisoformat((competition.get("date") or raw["date"]).replace("Z", "+00:00"))
    if starts.tzinfo is None:
        raise ValueError("Provider kickoff must include a time zone")
    external_id = str(raw["id"])
    if not external_id.isdigit():
        raise ValueError("Invalid provider game ID")

    def team(item):
        team = item["team"]
        label, abbr = team["displayName"], team["abbreviation"]
        if not label or len(label) > 60 or not abbr or len(abbr) > 4:
            raise ValueError("Invalid provider team")
        color = str(team.get("color", "78945d"))
        return label, abbr, f"#{color}" if re.fullmatch(r"[0-9a-fA-F]{6}", color) else "#78945d"

    def score(item):
        if state not in {"live", "final", "suspended"}:
            return None
        value = item.get("score")
        if value is None and state == "suspended":
            return None
        # Do not turn missing or malformed final scores into a 0–0 settlement.
        if not re.fullmatch(r"\d{1,3}", str(value)):
            raise ValueError("Provider score is missing or invalid")
        return int(value)

    return NFLGame(external_id, starts.astimezone(timezone.utc), *team(away), *team(home), state,
                   str(kind.get("shortDetail") or kind.get("description") or state)[:160], score(away), score(home), week)


def fetch_games(unresolved: list[str], now: datetime, include_remaining: bool = True) -> list[NFLGame]:
    # NFL's scoreboard accepts season/week queries, but rejects date ranges.
    # Use its own season calendar to handle playoffs and January season boundaries.
    with httpx.Client(timeout=10, headers={"User-Agent": "Sideline/0.2"}) as client:
        def scoreboard(params=None):
            response = client.get(f"{ESPN_BASE}/scoreboard", params=params)
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload.get("events"), list):
                raise ValueError("Provider response has no events list")
            return payload

        payload = scoreboard()
        season = payload["season"]
        calendar = payload["leagues"][0]["calendar"]
        weeks = {}
        for group in calendar:
            for entry in group.get("entries", []):
                season_type, number = int(group["value"]), int(entry["value"])
                label = str(entry.get("label") or f"Week {number}")
                if season_type == 1:
                    label = f"Preseason · {label}"
                elif season_type == 3:
                    label = f"Postseason · {label}"
                weeks[(season_type, number)] = NFLWeek(int(season["year"]), season_type, number, label[:80])
        current_key = (int(season["type"]), int(payload.get("week", {}).get("number", 0)))
        games = {game.external_id: game for game in
                 (parse_game(raw, weeks.get(current_key)) for raw in payload["events"])}
        lower, upper = now - timedelta(days=7), now + timedelta(days=1)
        for group in calendar:
            for entry in group.get("entries", []):
                start = datetime.fromisoformat(entry["startDate"].replace("Z", "+00:00"))
                end = datetime.fromisoformat(entry["endDate"].replace("Z", "+00:00"))
                if end <= lower or (not include_remaining and start > upper):
                    continue
                key = (int(group["value"]), int(entry["value"]))
                if key == current_key:
                    continue  # Already fetched the default current week.
                week = scoreboard({"dates": season["year"], "seasontype": group["value"], "week": entry["value"]})
                for game in (parse_game(raw, weeks[key]) for raw in week["events"]):
                    games[game.external_id] = game
        # Recover unfinished games missing from this window after outages/postponements.
        for external_id in unresolved:
            if external_id in games:
                continue
            response = client.get(f"{ESPN_BASE}/summary", params={"event": external_id})
            response.raise_for_status()
            game = parse_game(response.json()["header"])
            if game.external_id != external_id:
                raise ValueError("Provider returned the wrong game")
            games[external_id] = game
    return list(games.values())


def apply_games(db: Session, games: list[NFLGame], now: datetime) -> None:
    """One transaction for scores, final results, refunds, and balance changes."""
    for game in games:
        feed = db.scalar(select(EventFeed).where(EventFeed.external_id == game.external_id))
        if feed is None:
            event = Event(away_team=game.away_team, away_abbr=game.away_abbr, away_color=game.away_color,
                          home_team=game.home_team, home_abbr=game.home_abbr, home_color=game.home_color,
                          starts_at=game.starts_at, status="scheduled")
            # Fixed practice prices, deliberately unrelated to actual sportsbook lines.
            event.outcomes = [Outcome(market="moneyline", side=side, label=label, odds=-110)
                              for side, label in [("away", game.away_team), ("home", game.home_team)]]
            feed = EventFeed(event=event, external_id=game.external_id, status_detail=game.detail, synced_at=now)
            db.add(feed)
            db.flush()
        else:
            event = feed.event
        # Backfill metadata on existing games, even if they are already final.
        # Summary responses may omit the week; keep the saved value in that case.
        if game.week:
            if event.schedule is None:
                event.schedule = EventSchedule()
            event.schedule.season_year = game.week.season_year
            event.schedule.season_type = game.week.season_type
            event.schedule.week_number = game.week.week_number
            event.schedule.label = game.week.label
        # Share placement's event lock, including on PostgreSQL. Never regress a final
        # score or pay again if a delayed response or provider correction arrives.
        locked = db.execute(update(Event).where(Event.id == event.id, Event.status.not_in(["final", "cancelled"]))
                            .values(starts_at=game.starts_at))
        if locked.rowcount == 0:
            continue
        feed.synced_at, feed.status_detail = now, game.detail
        feed.has_started = feed.has_started or event.status == "live" or game.status == "live"
        if game.status in {"final", "cancelled"}:
            settle_event(db, event.id, game.away_score or 0, game.home_score or 0,
                         commit=False, cancelled=game.status == "cancelled")
        else:
            event.starts_at = game.starts_at
            # A stale response must not reopen a game after play has started.
            event.status = "unavailable" if feed.has_started and game.status == "scheduled" else game.status
            event.away_score, event.home_score = game.away_score, game.home_score
    db.commit()


class NFLFeed:
    def __init__(self, factory, mode: str):
        self.factory = factory
        self.mode = mode
        self.last_success: datetime | None = None
        self.last_schedule_refresh: datetime | None = None
        self.error: str | None = None
        self.stop = asyncio.Event()

    def status(self) -> dict:
        stale = self.last_success is None or utcnow() - self.last_success > timedelta(minutes=5)
        return {"mode": self.mode, "provider": "ESPN" if self.mode == "live" else "Demo",
                "last_success": self.last_success,
                "state": "demo" if self.mode == "demo" else "delayed" if self.error or stale else "ready",
                "message": self.error, "poll_seconds": POLL_SECONDS}

    def sync(self):
        try:
            now = utcnow()
            with self.factory() as db:
                unresolved = list(db.scalars(select(EventFeed.external_id).join(EventFeed.event)
                                            .where(Event.status.not_in(["final", "cancelled"]),
                                                   Event.starts_at <= now + timedelta(days=1))))
            include_remaining = self.last_schedule_refresh is None or (now - self.last_schedule_refresh).total_seconds() >= SCHEDULE_REFRESH_SECONDS
            games = fetch_games(unresolved, now, include_remaining)
            with self.factory() as db:
                apply_games(db, games, now)
            self.last_success, self.error = now, None
            if include_remaining:
                self.last_schedule_refresh = now
        except Exception:
            logger.exception("NFL feed refresh failed")
            self.error = "NFL updates are temporarily unavailable. Showing saved games and scores; retrying automatically."

    async def run(self):
        while not self.stop.is_set():
            await asyncio.to_thread(self.sync)
            try:
                await asyncio.wait_for(self.stop.wait(), timeout=POLL_SECONDS)
            except TimeoutError:
                pass
