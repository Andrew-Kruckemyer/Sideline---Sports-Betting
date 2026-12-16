"""nflverse CC BY 4.0 schedules/results. No direct ESPN requests or filler prices."""
import asyncio
import logging
import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..models import Event, EventContext, EventFeed, EventPrediction, EventSchedule, utcnow
from ..predictions.data import canonical, schedules
from ..predictions.runtime import PredictionEngine
from .betting import settle_event
from .draftkings import DraftKingsFeed, MoneylineBatch, apply_moneyline
from .forecast_evaluation import capture_comparisons
from .weather import WeatherService, refresh_forecasts

logger = logging.getLogger(__name__)
POLL_SECONDS = 300
# Original styling and plain team names; no third-party logos or artwork.
TEAMS = {
    'ARI': ('Arizona Cardinals', '#d65360'), 'ATL': ('Atlanta Falcons', '#df5360'),
    'BAL': ('Baltimore Ravens', '#a18bf6'), 'BUF': ('Buffalo Bills', '#3978f6'),
    'CAR': ('Carolina Panthers', '#45a9e4'), 'CHI': ('Chicago Bears', '#ef893e'),
    'CIN': ('Cincinnati Bengals', '#f18c43'), 'CLE': ('Cleveland Browns', '#ef893e'),
    'DAL': ('Dallas Cowboys', '#72a4d6'), 'DEN': ('Denver Broncos', '#ef893e'),
    'DET': ('Detroit Lions', '#45a9e4'), 'GB': ('Green Bay Packers', '#3aaf87'),
    'HOU': ('Houston Texans', '#df5360'), 'IND': ('Indianapolis Colts', '#72a4d6'),
    'JAX': ('Jacksonville Jaguars', '#3aaf9e'), 'KC': ('Kansas City Chiefs', '#ef4f61'),
    'LAC': ('Los Angeles Chargers', '#45a9e4'), 'LAR': ('Los Angeles Rams', '#72a4d6'),
    'LV': ('Las Vegas Raiders', '#a8b4c0'), 'MIA': ('Miami Dolphins', '#3aaf9e'),
    'MIN': ('Minnesota Vikings', '#b18cf0'), 'NE': ('New England Patriots', '#72a4d6'),
    'NO': ('New Orleans Saints', '#c7b178'), 'NYG': ('New York Giants', '#3978f6'),
    'NYJ': ('New York Jets', '#3aaf87'), 'PHI': ('Philadelphia Eagles', '#3aaf9e'),
    'PIT': ('Pittsburgh Steelers', '#e1c85d'), 'SEA': ('Seattle Seahawks', '#95cc48'),
    'SF': ('San Francisco 49ers', '#ef5964'), 'TB': ('Tampa Bay Buccaneers', '#ef5964'),
    'TEN': ('Tennessee Titans', '#72a4d6'), 'WSH': ('Washington Commanders', '#c7a05a'),
}


def data_mode() -> str:
    mode = os.getenv('NFL_DATA_MODE', 'live').lower()
    if mode not in {'live', 'demo'}:
        raise ValueError('NFL_DATA_MODE must be live or demo')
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
    neutral_site: bool = False
    home_rest: float = 7
    away_rest: float = 7
    legacy_id: str | None = None
    home_qb_id: str | None = None
    away_qb_id: str | None = None
    home_qb_name: str | None = None
    away_qb_name: str | None = None
    stadium: str | None = None
    roof: str | None = None


def parse_game(row: dict, now: datetime) -> NFLGame:
    away, home = canonical(row['away_team']), canonical(row['home_team'])
    if away == home or away not in TEAMS or home not in TEAMS:
        raise ValueError('Unknown or duplicate team')
    season, week = int(row['season']), int(row['week'])
    kind = row['game_type']
    labels = {'WC': 'Wild Card', 'DIV': 'Divisional', 'CON': 'Conference', 'SB': 'Super Bowl'}
    if kind not in {'REG', *labels}:
        raise ValueError('Unsupported game type')
    if not row['game_id'].startswith(f'{season}_'):
        raise ValueError('Invalid game identifier')
    time_known = bool(row.get('gametime'))
    # nflverse gametime is US Eastern; zoneinfo handles daylight saving changes.
    kickoff = datetime.fromisoformat(f"{row['gameday']}T{row.get('gametime') or '00:00'}").replace(tzinfo=ZoneInfo('America/New_York')).astimezone(timezone.utc)
    scores = [row.get('away_score', ''), row.get('home_score', '')]
    if bool(scores[0]) != bool(scores[1]):
        raise ValueError('A final result must have both scores')
    if all(value not in ('', None) for value in scores):
        if any(not str(value).isdigit() or not 0 <= int(value) <= 100 for value in scores):
            raise ValueError('Malformed final score')
        away_score, home_score = map(int, scores)
        status, detail = 'final', 'Final · nflverse published result'
    else:
        away_score = home_score = None
        status = 'scheduled' if time_known and kickoff > now else 'unavailable'
        detail = 'Scheduled' if status == 'scheduled' else 'Kickoff time TBD' if not time_known else 'Kickoff passed · awaiting published final result'
    return NFLGame(f"nflverse:{row['game_id']}", kickoff, TEAMS[away][0], away, TEAMS[away][1],
                   TEAMS[home][0], home, TEAMS[home][1], status, detail, away_score, home_score,
                   NFLWeek(season, 2 if kind == 'REG' else 3, week,
                           f'Week {week}' if kind == 'REG' else f'Postseason · {labels[kind]}'),
                   row.get('location') == 'Neutral', float(row.get('home_rest') or 7),
                   float(row.get('away_rest') or 7), row.get('espn') or None,
                   row.get('home_qb_id') or None, row.get('away_qb_id') or None,
                   row.get('home_qb_name') or None, row.get('away_qb_name') or None,
                   row.get('stadium') or None, row.get('roof') or None)


def apply_games(db: Session, games: list[NFLGame], now: datetime, predictor: PredictionEngine | None = None,
                moneylines: MoneylineBatch | None = None) -> None:
    """Reconcile old IDs and save scores, predictions, and payouts atomically."""
    for game in games:
        feed = db.scalar(select(EventFeed).where(EventFeed.external_id == game.external_id))
        if feed is None and game.legacy_id:
            feed = db.scalar(select(EventFeed).where(EventFeed.external_id == game.legacy_id))
        if feed is None and game.week:
            # A provider ID can differ while the matchup/week still identifies the fixture.
            candidates = db.scalars(select(EventFeed).join(EventFeed.event)
                                    .where(~EventFeed.external_id.like('nflverse:%'))).all()
            feed = next((candidate for candidate in candidates if
                         canonical(candidate.event.away_abbr) == game.away_abbr and
                         canonical(candidate.event.home_abbr) == game.home_abbr and
                         candidate.event.schedule and candidate.event.schedule.season_year == game.week.season_year and
                         candidate.event.schedule.week_number == game.week.week_number and
                         candidate.event.schedule.season_type == game.week.season_type), None)
        if feed is None:
            event = Event(away_team=game.away_team, away_abbr=game.away_abbr, away_color=game.away_color,
                          home_team=game.home_team, home_abbr=game.home_abbr, home_color=game.home_color,
                          starts_at=game.starts_at, status='scheduled')
            feed = EventFeed(event=event, external_id=game.external_id, status_detail=game.detail, synced_at=now)
            db.add(feed)
            db.flush()
        else:
            event = feed.event
            feed.external_id = game.external_id
        if game.week:
            if event.schedule is None:
                event.schedule = EventSchedule()
            for attr, value in [('season_year', game.week.season_year), ('season_type', game.week.season_type),
                                ('week_number', game.week.week_number), ('label', game.week.label)]:
                setattr(event.schedule, attr, value)
        # Update sourced display data even on final records; never rewrite settled scores.
        for attr in ('away_team', 'away_abbr', 'away_color', 'home_team', 'home_abbr', 'home_color'):
            setattr(event, attr, getattr(game, attr))
        feed.status_detail, feed.synced_at = game.detail, now
        locked = db.execute(update(Event).where(Event.id == event.id, Event.status.not_in(['final', 'cancelled']))
                            .values(starts_at=game.starts_at).execution_options(synchronize_session=False))
        if locked.rowcount == 0:
            continue
        if game.status in {'final', 'cancelled'}:
            settle_event(db, event.id, game.away_score or 0, game.home_score or 0,
                         commit=False, cancelled=game.status == 'cancelled')
        else:
            feed.has_started = feed.has_started or event.status == 'live' or game.starts_at <= now
            event.starts_at = game.starts_at
            event.status = 'unavailable' if feed.has_started and game.status == 'scheduled' else game.status
            event.away_score, event.home_score = game.away_score, game.home_score
            if event.status == 'scheduled':
                if event.context is None:
                    event.context = EventContext()
                event.context.home_qb_name = game.home_qb_name
                event.context.away_qb_name = game.away_qb_name
                event.context.stadium = game.stadium
                event.context.roof = game.roof
                event.context.injury_reports_available = False
            prediction = predictor.predict(game) if predictor and event.status == 'scheduled' else None
            if prediction:
                if event.prediction is None:
                    event.prediction = EventPrediction()
                for attr in ('home_probability', 'model_version', 'data_through', 'stats_through'):
                    setattr(event.prediction, attr, prediction[attr])
                event.prediction.generated_at = now
                event.context.injury_reports_available = prediction.get('injury_available', False)
            elif event.status == 'scheduled':
                event.prediction = None
            if event.status == 'scheduled' and moneylines is not None:
                apply_moneyline(event, game, moneylines)
    db.commit()


def retire_legacy(db: Session):
    """Unmatched legacy fixtures leave the board; pending virtual stakes are refunded."""
    feeds = db.scalars(select(EventFeed).where(~EventFeed.external_id.like('nflverse:%'))).all()
    for feed in feeds:
        feed.status_detail = 'Retired data source'
        if feed.event.status not in {'final', 'cancelled'}:
            settle_event(db, feed.event_id, 0, 0, commit=False, cancelled=True)
    db.commit()


class NFLFeed:
    def __init__(self, factory, mode: str):
        self.factory, self.mode = factory, mode
        self.last_success: datetime | None = None
        self.error: str | None = None
        self.stop = asyncio.Event()
        self.predictor = PredictionEngine()
        self.draftkings = DraftKingsFeed()
        self.weather = WeatherService()

    def status(self) -> dict:
        stale = self.last_success is None or utcnow() - self.last_success > timedelta(minutes=15)
        return {'mode': self.mode, 'provider': 'nflverse' if self.mode == 'live' else 'Demo',
                'last_success': self.last_success,
                'state': 'demo' if self.mode == 'demo' else 'delayed' if self.error or stale else 'ready',
                'message': self.error, 'poll_seconds': POLL_SECONDS,
                'odds_model': self.predictor.status(), 'draftkings': self.draftkings.status(), 'license': 'CC BY 4.0',
                'attribution_url': 'https://github.com/nflverse/nflverse-data'}

    def sync(self):
        try:
            rows = schedules(refresh=True)
            schedule_checked_at = utcnow()
            self.predictor.refresh(rows)
            now = utcnow()
            season = now.year if now.month >= 7 else now.year - 1
            # Reconcile all current-season games, not just a moving seven-day window.
            games = [parse_game(row, now) for row in rows if int(row['season']) == season]
            if not games:
                raise ValueError('No published current-season schedule')
            moneylines = self.draftkings.refresh(now) if any(game.status == 'scheduled' for game in games) else None
            with self.factory() as db:
                apply_games(db, games, now, self.predictor, moneylines)
                # Only retire unmatched records after a successful complete import.
                retire_legacy(db)
            if moneylines is not None:
                self.draftkings.last_success, self.draftkings.error = moneylines.checked_at, None
            self.last_success, self.error = now, None
            try:
                capture_comparisons(self.factory, games, self.predictor.artifact, schedule_checked_at)
            except Exception:
                logger.exception('Forecast comparison capture failed; schedule and odds remain available')
            try:
                refresh_forecasts(self.factory, games, self.weather, now)
            except Exception:
                logger.exception('Weather refresh failed; schedule and odds remain available')
        except Exception:
            logger.exception('NFL feed refresh failed')
            self.error = 'nflverse refresh delayed. Showing the last saved schedule and results.'

    async def run(self):
        while not self.stop.is_set():
            await asyncio.to_thread(self.sync)
            try:
                await asyncio.wait_for(self.stop.wait(), timeout=POLL_SECONDS)
            except TimeoutError:
                pass
