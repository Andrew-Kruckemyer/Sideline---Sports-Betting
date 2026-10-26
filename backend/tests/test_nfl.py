from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from threading import Event as ThreadEvent
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.main import app
from app.models import Event, EventFeed, EventSchedule, Outcome, utcnow
from app.services import nfl


def payload(name="STATUS_SCHEDULED", state="pre", completed=False, away="0", home="0"):
    return {"id": "401234567", "date": (utcnow() + timedelta(days=1)).isoformat(),
            "status": {"type": {"name": name, "state": state, "completed": completed,
                                  "shortDetail": "Final" if completed else "Q3 8:21"}},
            "competitions": [{"competitors": [
                {"homeAway": "home", "score": home, "team": {"displayName": "Chicago Bears", "abbreviation": "CHI", "color": "0b1c3a"}},
                {"homeAway": "away", "score": away, "team": {"displayName": "Detroit Lions", "abbreviation": "DET", "color": "0076b6"}},
            ]}]}


def save(factory, game, now=None):
    with factory() as db:
        nfl.apply_games(db, [game], now or utcnow())
        return db.scalar(select(EventFeed).where(EventFeed.external_id == game.external_id)).event_id


def wager(client, factory, event_id):
    with factory() as db:
        pick = db.scalar(select(Outcome).where(Outcome.event_id == event_id, Outcome.side == "away"))
        pick_id = pick.id
    response = client.post("/api/bets", json={"outcome_id": pick_id, "stake": "100", "request_id": str(uuid4())})
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.parametrize("name,state,completed,expected", [
    ("STATUS_SCHEDULED", "pre", False, "scheduled"),
    ("STATUS_IN_PROGRESS", "in", False, "live"),
    ("STATUS_HALFTIME", "in", False, "live"),
    ("STATUS_FINAL", "post", True, "final"),
    ("STATUS_FINAL_OVERTIME", "post", True, "final"),
    ("STATUS_FINAL", "post", False, "unavailable"),
    ("STATUS_POSTPONED", "pre", False, "postponed"),
    ("STATUS_CANCELED", "post", True, "cancelled"),
    ("STATUS_SUSPENDED", "in", False, "suspended"),
    ("STATUS_DELAYED", "pre", False, "suspended"),
    ("STATUS_UNKNOWN", "pre", False, "unavailable"),
])
def test_parse_provider_states(name, state, completed, expected):
    game = nfl.parse_game(payload(name, state, completed, away="21", home="14"))
    assert game.status == expected
    assert game.away_team == "Detroit Lions" and game.home_abbr == "CHI"
    assert game.starts_at.tzinfo is not None
    assert game.away_color == "#0076b6"
    assert game.away_score == (21 if expected in {"live", "final", "suspended"} else None)


@pytest.mark.parametrize("score", [None, "", "invalid", "-1", "1.5"])
def test_invalid_final_score_never_settles(score):
    with pytest.raises(ValueError):
        nfl.parse_game(payload("STATUS_FINAL", "post", True, away=score))


def test_import_is_additive_and_idempotent(environment):
    client, factory = environment
    before = client.get("/api/events").json()
    game = nfl.parse_game(payload())
    event_id = save(factory, game)
    assert save(factory, game) == event_id
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(Event)) == 7
        assert db.scalar(select(func.count()).select_from(EventFeed)) == 1
        assert len(db.get(Event, event_id).outcomes) == 2
    assert client.get("/api/events").json() == before
    app.state.nfl_feed.mode = "live"
    games = client.get("/api/events").json()
    assert len(games) == 1 and games[0]["source"] == "espn"
    assert games[0]["scores_updated_at"].endswith(("Z", "+00:00"))
    response = client.post(f"/api/simulation/events/{event_id}/settle", json={"away_score": 40, "home_score": 0})
    assert response.status_code == 409


def test_live_scores_close_betting_and_final_credits_once(environment):
    client, factory = environment
    game = nfl.parse_game(payload())
    event_id = save(factory, game)
    bet = wager(client, factory, event_id)
    save(factory, replace(game, status="live", away_score=14, home_score=10))
    assert client.get("/api/bets").json()[0]["status"] == "pending"
    assert client.post("/api/bets/quote", json={"outcome_id": bet["outcome_id"], "stake": "100"}).status_code == 409
    assert client.post("/api/bets", json={"outcome_id": bet["outcome_id"], "stake": "100", "request_id": str(uuid4())}).status_code == 409
    # Repeated stale pregame responses cannot reopen a game that has started.
    save(factory, game)
    save(factory, game)
    assert client.post("/api/bets/quote", json={"outcome_id": bet["outcome_id"], "stake": "100"}).status_code == 409
    save(factory, replace(game, status="final", away_score=28, home_score=21))
    expected = 990_000 + bet["potential_return_cents"]
    assert client.get("/api/me").json()["balance_cents"] == expected
    save(factory, replace(game, status="final", away_score=0, home_score=21))
    save(factory, game)
    saved = client.get("/api/bets").json()[0]
    assert saved["status"] == "won" and saved["event"]["away_score"] == 28
    assert client.get("/api/me").json()["balance_cents"] == expected


def test_cancellation_refunds_once(environment):
    client, factory = environment
    game = nfl.parse_game(payload())
    event_id = save(factory, game)
    wager(client, factory, event_id)
    save(factory, replace(game, status="cancelled"))
    save(factory, replace(game, status="cancelled"))
    saved = client.get("/api/bets").json()[0]
    assert saved["status"] == "push" and saved["return_cents"] == 10000
    assert saved["event"]["status"] == "cancelled" and saved["event"]["away_score"] is None
    assert client.get("/api/me").json()["balance_cents"] == 1_000_000


def test_postponement_reschedule_and_missing_updates(environment):
    client, factory = environment
    game = nfl.parse_game(payload())
    event_id = save(factory, game)
    bet = wager(client, factory, event_id)
    save(factory, replace(game, status="postponed"))
    assert client.get("/api/bets").json()[0]["status"] == "pending"
    assert client.post("/api/bets/quote", json={"outcome_id": bet["outcome_id"], "stake": "100"}).status_code == 409
    rescheduled = replace(game, starts_at=game.starts_at + timedelta(days=2))
    save(factory, rescheduled)
    assert client.post("/api/bets/quote", json={"outcome_id": bet["outcome_id"], "stake": "100"}).status_code == 200
    save(factory, rescheduled, utcnow() - timedelta(minutes=6))
    assert client.post("/api/bets/quote", json={"outcome_id": bet["outcome_id"], "stake": "100"}).status_code == 409
    assert client.post("/api/bets", json={"outcome_id": bet["outcome_id"], "stake": "100", "request_id": str(uuid4())}).status_code == 409
    assert client.get("/api/me").json()["balance_cents"] == 990_000


def test_feed_failure_preserves_data_and_recovers(environment, monkeypatch):
    client, factory = environment
    game = nfl.parse_game(payload())
    worker = nfl.NFLFeed(factory, "live")
    monkeypatch.setattr(nfl, "fetch_games", lambda *_: [game])
    worker.sync()
    assert worker.status()["state"] == "ready"
    last_success = worker.last_success
    event_id = save(factory, game)
    wager(client, factory, event_id)

    def fail(*_):
        raise httpx.ReadTimeout("Provider timed out")

    monkeypatch.setattr(nfl, "fetch_games", fail)
    worker.sync()
    assert worker.status()["state"] == "delayed" and worker.last_success == last_success
    assert client.get("/api/bets").json()[0]["status"] == "pending"
    assert client.get("/api/me").json()["balance_cents"] == 990_000
    monkeypatch.setattr(nfl, "fetch_games", lambda *_: [replace(game, status="final", away_score=21, home_score=21)])
    worker.sync()
    assert worker.status()["state"] == "ready"
    assert client.get("/api/me").json()["balance_cents"] == 1_000_000


def test_fetch_scoreboard_and_recover_old_unresolved_game(monkeypatch):
    current = payload()
    older = deepcopy(current)
    older["id"] = "401111111"
    older["competitions"][0]["date"] = older["date"]
    older["competitions"][0]["status"] = older.pop("status")
    requests = []

    def handle(request):
        requests.append(request)
        if request.url.path.endswith("scoreboard"):
            return httpx.Response(200, json={"events": [current], "season": {"year": 2026, "type": 2}, "leagues": [{"calendar": []}]})
        assert request.url.params["event"] == "401111111"
        return httpx.Response(200, json={"header": older})

    original_client = httpx.Client
    monkeypatch.setattr(nfl.httpx, "Client", lambda **kwargs: original_client(transport=httpx.MockTransport(handle), **kwargs))
    games = nfl.fetch_games(["401111111", "401234567"], utcnow())
    assert {game.external_id for game in games} == {"401111111", "401234567"}
    assert len(requests) == 2


def test_malformed_response_and_http_error_fail_closed(monkeypatch):
    original_client = httpx.Client
    for response in [httpx.Response(200, json={"error": "unavailable"}), httpx.Response(503)]:
        monkeypatch.setattr(nfl.httpx, "Client", lambda **kwargs: original_client(transport=httpx.MockTransport(lambda _: response), **kwargs))
        with pytest.raises((ValueError, httpx.HTTPStatusError)):
            nfl.fetch_games([], utcnow())


def test_calendar_uses_season_year_for_january_and_skips_current_week(monkeypatch):
    now = datetime(2027, 1, 15, tzinfo=timezone.utc)
    calendar = [{"value": "2", "entries": [{"value": "18", "startDate": "2027-01-06T08:00Z", "endDate": "2027-01-13T08:00Z"}]},
                {"value": "3", "entries": [
                    {"value": "1", "startDate": "2027-01-13T08:00Z", "endDate": "2027-01-20T08:00Z"},
                    {"value": "2", "startDate": "2027-01-20T08:00Z", "endDate": "2027-01-27T08:00Z"},
                    {"value": "3", "startDate": "2027-01-27T08:00Z", "endDate": "2027-02-03T08:00Z"},
                    {"value": "4", "startDate": "2027-02-03T08:00Z", "endDate": "2027-02-16T08:00Z"}]}]
    queries = []

    def handle(request):
        queries.append(dict(request.url.params))
        return httpx.Response(200, json={"events": [], "season": {"year": 2026, "type": 3},
                                        "week": {"number": 1}, "leagues": [{"calendar": calendar}]})

    original_client = httpx.Client
    monkeypatch.setattr(nfl.httpx, "Client", lambda **kwargs: original_client(transport=httpx.MockTransport(handle), **kwargs))
    assert nfl.fetch_games([], now) == []
    assert queries == [{}, {"dates": "2026", "seasontype": "2", "week": "18"},
                       {"dates": "2026", "seasontype": "3", "week": "2"},
                       {"dates": "2026", "seasontype": "3", "week": "3"},
                       {"dates": "2026", "seasontype": "3", "week": "4"}]


def test_remaining_season_includes_week_18_and_retains_provider_week(monkeypatch):
    now = datetime(2026, 10, 21, tzinfo=timezone.utc)
    entries = [{"value": "7", "label": "Week 7", "startDate": "2026-10-21T07:00Z", "endDate": "2026-10-28T07:00Z"},
               {"value": "18", "label": "Week 18", "startDate": "2027-01-06T08:00Z", "endDate": "2027-01-13T08:00Z"}]
    requests = []

    def handle(request):
        requests.append(dict(request.url.params))
        future = bool(request.url.params)
        game = payload()
        game["id"] = "401000018" if future else "401000007"
        # A rescheduled kickoff must not determine the game's official week.
        game["date"] = "2027-01-14T01:00Z" if future else "2026-10-23T01:00Z"
        return httpx.Response(200, json={"events": [game], "season": {"year": 2026, "type": 2},
                                        "week": {"number": 18 if future else 7}, "leagues": [{"calendar": [{"value": "2", "entries": entries}]}]})

    original_client = httpx.Client
    monkeypatch.setattr(nfl.httpx, "Client", lambda **kwargs: original_client(transport=httpx.MockTransport(handle), **kwargs))
    games = nfl.fetch_games([], now)
    assert len(games) == 2
    assert games[1].week == nfl.NFLWeek(2026, 2, 18, "Week 18")
    assert requests == [{}, {"dates": "2026", "seasontype": "2", "week": "18"}]
    requests.clear()
    assert len(nfl.fetch_games([], now, include_remaining=False)) == 1
    assert requests == [{}]


def test_week_backfill_preserves_existing_bets_and_final_results(environment):
    client, factory = environment
    game = nfl.parse_game(payload())
    event_id = save(factory, game)
    bet = wager(client, factory, event_id)
    final = replace(game, status="final", away_score=28, home_score=21)
    save(factory, final)
    before = client.get("/api/me").json()
    week = nfl.NFLWeek(2026, 2, 7, "Week 7")
    assert save(factory, replace(final, week=week)) == event_id
    app.state.nfl_feed.mode = "live"
    saved = client.get("/api/events").json()[0]
    assert saved["schedule"] == {"season_year": 2026, "season_type": 2, "week_number": 7, "label": "Week 7"}
    assert saved["status"] == "final" and saved["away_score"] == 28
    assert client.get("/api/bets").json()[0]["id"] == bet["id"]
    assert client.get("/api/me").json() == before
    # A summary update without week information must not erase the schedule.
    save(factory, final)
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(EventSchedule)) == 1
        assert db.get(Event, event_id).schedule.week_number == 7


def test_schedule_refresh_is_throttled_and_future_games_do_not_trigger_summaries(environment, monkeypatch):
    _, factory = environment
    game = replace(nfl.parse_game(payload()), starts_at=utcnow() + timedelta(days=30))
    save(factory, game)
    calls = []

    def fetch(unresolved, now, include_remaining):
        calls.append((unresolved, include_remaining))
        return [game]

    monkeypatch.setattr(nfl, "fetch_games", fetch)
    worker = nfl.NFLFeed(factory, "live")
    worker.sync()
    worker.sync()
    worker.last_schedule_refresh -= timedelta(seconds=nfl.SCHEDULE_REFRESH_SECONDS)
    worker.sync()
    assert calls == [([], True), ([], False), ([], True)]


def test_unconfirmed_kickoff_is_visible_but_not_open():
    raw = payload()
    raw["competitions"][0]["timeValid"] = False
    assert nfl.parse_game(raw).status == "unavailable"


def test_live_lifespan_runs_feed_and_stops_cleanly(environment, monkeypatch):
    _, factory = environment
    refreshed = ThreadEvent()
    original_sync = nfl.NFLFeed.sync
    monkeypatch.setenv("NFL_DATA_MODE", "live")
    monkeypatch.setattr(nfl, "fetch_games", lambda *_: [nfl.parse_game(payload())])

    def sync(worker):
        original_sync(worker)
        refreshed.set()

    monkeypatch.setattr(nfl.NFLFeed, "sync", sync)
    with TestClient(app) as client:
        assert refreshed.wait(timeout=5)
        assert client.get("/api/feed").json()["state"] == "ready"
        games = client.get("/api/events").json()
        assert len(games) == 1 and games[0]["source"] == "espn"
        worker = app.state.nfl_feed
    assert worker.stop.is_set()


def test_invalid_data_mode_is_reported(monkeypatch):
    monkeypatch.setenv("NFL_DATA_MODE", "typo")
    with pytest.raises(ValueError, match="NFL_DATA_MODE"):
        nfl.data_mode()


def test_sync_rolls_back_scores_and_credits_together(environment, monkeypatch):
    client, factory = environment
    game = nfl.parse_game(payload())
    event_id = save(factory, game)
    wager(client, factory, event_id)
    original = nfl.settle_event

    def fail_after_settlement(*args, **kwargs):
        original(*args, **kwargs)
        raise RuntimeError("Interrupted sync")

    monkeypatch.setattr(nfl, "fetch_games", lambda *_: [replace(game, status="final", away_score=28, home_score=21)])
    monkeypatch.setattr(nfl, "settle_event", fail_after_settlement)
    worker = nfl.NFLFeed(factory, "live")
    worker.sync()
    assert worker.status()["state"] == "delayed"
    assert client.get("/api/bets").json()[0]["status"] == "pending"
    assert client.get("/api/me").json()["balance_cents"] == 990_000
    with factory() as db:
        assert db.get(Event, event_id).status == "scheduled"
