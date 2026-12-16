import json
import logging
from datetime import datetime, timezone

from .data import data_dir
from .model import BASE_FEATURES, FEATURES, predict
from .train import run

logger = logging.getLogger(__name__)
REFRESH_SECONDS = 900


class PredictionEngine:
    def __init__(self):
        self.artifact: dict | None = None
        self.last_checked: datetime | None = None
        self.error: str | None = None
        self.result_signature: tuple | None = None
        path = data_dir() / "models" / "winner.json"
        if path.exists():
            try:
                artifact = json.loads(path.read_text())
                if (artifact["schema"], artifact["features"]) not in ((1, BASE_FEATURES), (2, FEATURES)):
                    raise ValueError("Unsupported model schema")
                self.artifact = artifact
            except (ValueError, KeyError):
                self.error = "Saved model could not be loaded. Waiting for retraining."

    def refresh(self, schedule: list[dict]):
        now = datetime.now(timezone.utc)
        signature = tuple((row["game_id"], row["home_score"], row["away_score"]) for row in schedule if row["home_score"] and row["away_score"])
        if signature == self.result_signature and self.last_checked and (now - self.last_checked).total_seconds() < REFRESH_SECONDS:
            return
        self.last_checked = now
        self.result_signature = signature
        try:
            self.artifact = run(refresh=True, schedule=schedule)
            self.error = None
        except Exception:
            logger.exception("Winner model refresh failed")
            self.error = "Model refresh delayed. Any estimates shown use the displayed data cutoff."

    def status(self) -> dict:
        if not self.artifact:
            return {"state": "unavailable", "message": self.error or "Downloading data and training the winner model."}
        artifact = self.artifact
        age = (datetime.now(timezone.utc).date() - datetime.fromisoformat(artifact["results_through"]).date()).days
        return {"state": "stale" if age > 14 else "delayed" if self.error else "ready",
                "message": self.error, "name": artifact["name"], "version": artifact["version"],
                "results_through": artifact["results_through"], "stats_through": artifact["stats_through"],
                "training_games": artifact["training_games"], "trained_at": artifact["trained_at"],
                "report": artifact["report"], "refresh_seconds": REFRESH_SECONDS}

    def predict(self, game) -> dict | None:
        if not self.artifact or self.status()["state"] == "stale" or not game.week:
            return None
        return predict(self.artifact, game.home_abbr, game.away_abbr, game.week.season_year,
                       game.starts_at.date(), game.neutral_site, game.home_rest, game.away_rest,
                       week=game.week.week_number, home_qb_id=game.home_qb_id,
                       away_qb_id=game.away_qb_id)
