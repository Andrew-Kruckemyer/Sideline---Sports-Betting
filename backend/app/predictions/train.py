"""Run from backend/: python -m app.predictions.train [--offline] [--as-of YYYY-MM-DD]."""
import argparse
import json
import logging
from datetime import date, datetime, timezone

from .data import data_dir, injury_reports, schedules, team_stats
from .model import save_artifact, train


def run(refresh: bool = True, as_of: date | None = None, schedule: list[dict] | None = None) -> dict:
    cutoff = as_of or datetime.now(timezone.utc).date()
    games = schedule if schedule is not None else schedules(refresh)
    seasons = sorted({int(r["season"]) for r in games if int(r["season"]) >= 2016 and r["gameday"] < cutoff.isoformat() and r["home_score"] and r["away_score"]})
    stats = team_stats(seasons, refresh)
    try:
        injuries = injury_reports(seasons, refresh)
    except Exception:
        logging.getLogger(__name__).warning("Injury release unavailable; keeping the base model", exc_info=True)
        try:
            injuries = injury_reports(seasons, refresh=False)
        except (OSError, ValueError):
            injuries = []
    artifact = train(games, stats, cutoff, injuries, include_comparison=True)
    if injuries:
        metadata = data_dir() / f"injuries_{max(seasons)}.csv.metadata.json"
        if metadata.exists():
            try:
                artifact["injury_source"] = json.loads(metadata.read_text())
            except (OSError, ValueError):
                logging.getLogger(__name__).warning("Could not read injury snapshot metadata")
    save_artifact(artifact, data_dir() / "models")
    return artifact


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Only use already downloaded files")
    parser.add_argument("--as-of", type=date.fromisoformat)
    args = parser.parse_args()
    artifact = run(not args.offline, args.as_of)
    print(json.dumps({key: artifact[key] for key in ("name", "version", "training_games", "results_through", "stats_through", "report")}, indent=2))
