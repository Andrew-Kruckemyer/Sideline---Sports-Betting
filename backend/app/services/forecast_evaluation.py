"""Capture and score paired forecasts independently of virtual betting."""
import argparse
import json
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select

from ..database import SessionLocal
from ..models import Event, EventFeed, ForecastComparison, utcnow
from ..predictions.comparison import compare_sample, score_predictions
from ..predictions.model import FEATURES, prediction_inputs

CUTOFF = timedelta(hours=1)
WINDOW = timedelta(minutes=10)
NAMES = ("base", "injury_qb")
NFL_TIMEZONE = ZoneInfo("America/New_York")


def capture_comparisons(factory, games, artifact: dict | None, schedule_checked_at: datetime,
                        *, clock=utcnow) -> int:
    comparison = (artifact or {}).get("comparison")
    if not comparison:
        return 0
    observed_at = clock()
    if observed_at - schedule_checked_at > WINDOW:
        return 0
    if observed_at.date() - datetime.fromisoformat(artifact["results_through"]).date() > timedelta(days=14):
        return 0
    eligible = [
        game for game in games
        if game.status == "scheduled" and game.week and game.week.season_year == comparison["season"]
        and CUTOFF <= game.starts_at - observed_at <= CUTOFF + WINDOW
    ]
    if not eligible:
        return 0

    saved = 0
    with factory() as db:
        for game in eligible:
            row = db.execute(select(Event.id, Event.starts_at, Event.status)
                             .join(EventFeed).where(EventFeed.external_id == game.external_id)).one_or_none()
            if not row or row.status != "scheduled" or as_utc(row.starts_at) != game.starts_at:
                continue
            inputs = prediction_inputs(
                artifact, game.home_abbr, game.away_abbr, game.week.season_year,
                game.starts_at.astimezone(NFL_TIMEZONE).date(), game.neutral_site,
                game.home_rest, game.away_rest, game.week.week_number, game.home_qb_id, game.away_qb_id,
            )
            if inputs is None:
                continue
            predictions = compare_sample(comparison["variants"], inputs)
            inputs["features"] = dict(zip(FEATURES, inputs.pop("x")))
            inputs.update({"schedule_checked_at": schedule_checked_at.isoformat(),
                           "injury_source": artifact.get("injury_source"),
                           "results_through": artifact["results_through"], "stats_through": artifact["stats_through"],
                           "data_version": artifact["version"], "artifact_built_at": artifact["trained_at"]})
            snapshot = db.get(ForecastComparison, (row.id, game.starts_at))
            if snapshot is not None and as_utc(snapshot.observed_at) >= observed_at:
                continue
            if snapshot is None:
                snapshot = ForecastComparison(event_id=row.id, kickoff_at=game.starts_at)
                db.add(snapshot)
            snapshot.observed_at = observed_at
            snapshot.inputs = inputs
            snapshot.predictions = predictions
            saved += 1
        db.commit()
    return saved


def as_utc(timestamp: datetime) -> datetime:
    return timestamp.replace(tzinfo=timezone.utc) if timestamp.tzinfo is None else timestamp.astimezone(timezone.utc)


def evaluation_report(db) -> dict:
    snapshots = db.execute(select(ForecastComparison, Event.starts_at, Event.status, Event.home_score, Event.away_score)
                           .join(Event, Event.id == ForecastComparison.event_id)
                           .order_by(ForecastComparison.observed_at)).all()
    counts = dict(pending=0, decisive=0, tied=0, cancelled=0, superseded=0)
    scored = []
    for snapshot, kickoff, status, home, away in snapshots:
        if as_utc(snapshot.kickoff_at) != as_utc(kickoff):
            counts["superseded"] += 1
        elif status == "cancelled":
            counts["cancelled"] += 1
        elif status != "final" or home is None or away is None:
            counts["pending"] += 1
        elif home == away:
            counts["tied"] += 1
        else:
            counts["decisive"] += 1
            scored.append({"outcome": float(home > away), "predictions": snapshot.predictions})
    return {"capture_window_minutes_before_kickoff": [60, 70], "counts": counts,
            "scores": score_predictions(scored, NAMES)}


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    with SessionLocal() as session:
        print(json.dumps(evaluation_report(session), indent=2, allow_nan=False))
