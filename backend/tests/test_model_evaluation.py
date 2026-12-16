from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.models import Event, ForecastComparison
from app.predictions.backtest import replay
from app.predictions.comparison import fit_comparison
from app.predictions.model import FEATURES
from app.services.betting import settle_event
from app.services.forecast_evaluation import capture_comparisons, evaluation_report
from app.services.nfl import apply_games, parse_game


def sample(i, season, *, injury=True, qb=True):
    return {"game_id": f"{season}-{i}", "date": f"{season}-10-01", "season": season, "week": 1,
            "x": [i / 10, 1.] + [0.] * (len(FEATURES) - 2), "y": float(i % 2),
            "injury_available": injury, "qb_available": qb}


def test_replay_freezes_fits_and_falls_back_for_missing_features():
    prior = [sample(i, 2024) for i in range(250)]
    season = [sample(i, 2025) for i in range(249)] + [sample(249, 2025, injury=False)]
    rows, original = replay(prior + season, [2025])
    changed = [{**row, "y": 1 - row["y"]} for row in season]
    replayed, alternate = replay(prior + changed, [2025])
    assert original["fits"] == alternate["fits"]
    assert [row["predictions"] for row in rows] == [row["predictions"] for row in replayed]
    last = rows[-1]["predictions"]
    assert last["injury_qb"] == {**last["base"], "fallback": True}
    assert original["overall"]["all_games"]["injury_qb"]["fallback_games"] == 1
    assert original["overall"]["both_available"]["base"]["games"] == 249


def test_capture_before_cutoff_and_grade_after_settlement(environment):
    _, factory = environment
    kickoff = datetime(2026, 11, 15, 18, tzinfo=timezone.utc)
    game = parse_game({"game_id": "2026_11_NYG_WAS", "season": "2026", "week": "11", "game_type": "REG",
                       "away_team": "NYG", "home_team": "WAS", "gameday": "2026-11-15", "gametime": "13:00",
                       "home_qb_id": "new", "away_qb_id": "same"}, kickoff - timedelta(hours=2))
    with factory() as db:
        apply_games(db, [game], kickoff - timedelta(hours=2))
        event_id = db.scalar(select(Event.id).where(Event.home_abbr == "WSH", Event.starts_at == kickoff))
    prior = [sample(i, 2025) for i in range(250)]
    variants = fit_comparison(prior)
    artifact = {"season": 2026, "version": "data-v1", "results_through": "2026-11-08",
                "stats_through": "2026-11-08", "trained_at": "2026-11-15T16:40:00Z",
                "comparison": {"season": 2026, "variants": {k: variants[k] for k in ("base", "injury_qb")}},
                "teams": {team: {"rating": 1500., "season": 2026,
                                 "games": [{"date": "2026-11-08", "season": 2026, "qb_id": qb}]}
                          for team, qb in (("WSH", "old"), ("NYG", "same"))}}

    def capture(minutes):
        timestamp = kickoff - timedelta(minutes=minutes)
        return capture_comparisons(factory, [game], artifact, timestamp, clock=lambda: timestamp)

    assert capture(71) == 0
    assert capture(68) == 1
    report = {"out": 1., "questionable": 0., "qb_out": 0.}
    artifact["injury_reports"] = {"2026:11:WSH": report, "2026:11:NYG": report}
    assert capture(60) == 1
    assert capture(60) == 0
    assert capture(59) == 0
    with factory() as db:
        snapshot = db.scalar(select(ForecastComparison))
        assert snapshot.event_id == event_id
        assert snapshot.inputs["features"]["qb_change_difference"] == 1.
        assert not snapshot.predictions["injury_qb"]["fallback"]
        assert evaluation_report(db)["counts"]["pending"] == 1
        settle_event(db, event_id, 14, 28)
        report = evaluation_report(db)
        assert report["counts"]["decisive"] == 1
        assert report["scores"]["base"]["games"] == report["scores"]["injury_qb"]["games"] == 1
