"""DraftKings NFL moneylines from The Odds API, with an independent refresh cadence."""
import os
import re
from dataclasses import dataclass
from datetime import datetime, timedelta

import httpx

from ..models import DraftKingsMoneyline, DraftKingsMoneylineLinks, Event, Outcome, utcnow

URL = "https://api.the-odds-api.com/v4/sports/americanfootball_nfl/odds"
REFRESH_INTERVAL = timedelta(hours=2)
KICKOFF_TOLERANCE = timedelta(minutes=30)


@dataclass(frozen=True)
class Moneyline:
    provider_event_id: str
    home_team: str
    away_team: str
    kickoff_at: datetime
    book_updated_at: datetime
    home_odds: int
    away_odds: int
    home_outcome_id: str | None = None
    away_outcome_id: str | None = None


@dataclass(frozen=True)
class MoneylineBatch:
    checked_at: datetime
    lines: list[Moneyline]

    def match(self, game) -> Moneyline | None:
        matches = [
            line for line in self.lines
            if line.home_team.casefold() == game.home_team.casefold()
            and line.away_team.casefold() == game.away_team.casefold()
            and abs(line.kickoff_at - game.starts_at) <= KICKOFF_TOLERANCE
        ]
        return matches[0] if len(matches) == 1 else None


def timestamp(raw: str) -> datetime:
    result = datetime.fromisoformat(raw)
    if result.tzinfo is None:
        raise ValueError("Odds API timestamps require a timezone")
    return result


def outcome_id(raw: object) -> str | None:
    if isinstance(raw, str) and re.fullmatch(r"0ML[0-9]{1,48}_[0-9]{1,10}", raw):
        return raw
    return None


def parse_moneylines(payload: list, checked_at: datetime) -> MoneylineBatch:
    if not isinstance(payload, list):
        raise ValueError("Expected an Odds API game list")
    lines = []
    for game in payload:
        try:
            kickoff = timestamp(game["commence_time"])
            if kickoff <= checked_at:
                continue
            book = next(b for b in game["bookmakers"] if b["key"] == "draftkings")
            market = next(m for m in book["markets"] if m["key"] == "h2h")
            book_updated = timestamp(market.get("last_update") or book["last_update"])
            home, away = game["home_team"], game["away_team"]
            outcomes = market["outcomes"]
            prices = {outcome["name"]: outcome["price"] for outcome in outcomes}
            if len(outcomes) != 2 or set(prices) != {home, away} or home == away:
                continue
            if any(type(price) is not int or abs(price) < 100 or abs(price) > 1_000_000 for price in prices.values()):
                continue
            ids = {outcome["name"]: outcome_id(outcome.get("sid")) for outcome in outcomes}
            lines.append(Moneyline(
                game["id"], home, away, kickoff, book_updated, prices[home], prices[away], ids[home], ids[away],
            ))
        except (KeyError, StopIteration, TypeError, ValueError, AttributeError):
            continue
    return MoneylineBatch(checked_at, lines)


class DraftKingsFeed:
    def __init__(self):
        self.key = os.getenv("ODDS_API_KEY", "").strip()
        self.last_checked: datetime | None = None
        self.last_success: datetime | None = None
        self.error: str | None = None

    def refresh(self, now: datetime) -> MoneylineBatch | None:
        if not self.key or (self.last_checked and now - self.last_checked < REFRESH_INTERVAL):
            return None
        self.last_checked = now
        try:
            response = httpx.get(
                URL, params={"apiKey": self.key, "bookmakers": "draftkings", "markets": "h2h",
                             "oddsFormat": "american", "dateFormat": "iso", "includeSids": "true"}, timeout=12,
            )
            if response.status_code in (401, 403):
                self.error = "The Odds API rejected the configured key."
                return None
            if response.status_code in (422, 429):
                self.error = "The Odds API quota or rate limit is preventing updates."
                return None
            response.raise_for_status()
            return parse_moneylines(response.json(), utcnow())
        except (httpx.HTTPError, ValueError):
            # HTTPX request errors can contain the URL and secret query parameter.
            self.error = "DraftKings prices are temporarily unavailable from The Odds API."
            return None

    def status(self) -> dict:
        if not self.key:
            return {"state": "unconfigured", "message": "DraftKings prices require an Odds API key."}
        if self.error:
            return {"state": "delayed", "message": self.error}
        if self.last_success is None:
            return {"state": "waiting", "message": "Waiting for the first DraftKings price update."}
        return {"state": "ready", "last_success": self.last_success.isoformat()}


def apply_moneyline(event: Event, game, batch: MoneylineBatch) -> None:
    """Called under the same event lock used to accept virtual wagers."""
    line = batch.match(game) if game.starts_at > batch.checked_at else None
    if line is None:
        if event.moneyline is not None:
            event.moneyline.available = False
        return
    if event.moneyline is None:
        event.moneyline = DraftKingsMoneyline()
    market = event.moneyline
    market.provider_event_id = line.provider_event_id
    market.kickoff_at = game.starts_at
    market.checked_at = batch.checked_at
    market.book_updated_at = line.book_updated_at
    market.available = True
    if line.home_outcome_id or line.away_outcome_id:
        if market.links is None:
            market.links = DraftKingsMoneylineLinks()
        market.links.home_id = line.home_outcome_id
        market.links.away_id = line.away_outcome_id
    else:
        market.links = None
    for side, team, price in (("away", game.away_team, line.away_odds), ("home", game.home_team, line.home_odds)):
        outcome = next((item for item in event.outcomes if item.market == "moneyline" and item.side == side), None)
        if outcome is None:
            event.outcomes.append(Outcome(market="moneyline", side=side, label=team, odds=price))
        else:
            outcome.label, outcome.odds = team, price
