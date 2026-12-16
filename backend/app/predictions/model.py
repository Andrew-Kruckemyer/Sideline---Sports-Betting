"""Pregame rolling features + a regularized logistic model. No market odds inputs."""
import hashlib
import json
import math
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from itertools import groupby
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, brier_score_loss, log_loss
from sklearn.preprocessing import StandardScaler

from .data import canonical

BASE_FEATURES = ["elo_difference", "home_field", "rest_difference", "recent_margin_difference",
            "offensive_epa_difference", "defensive_epa_allowed_difference", "passing_epa_difference",
            "rushing_epa_difference", "passing_cpoe_difference", "turnover_rate_difference",
            "sack_rate_difference", "advanced_history_difference"]
EXTRA_FEATURES = ["injury_out_difference", "injury_questionable_difference", "qb_out_difference", "qb_change_difference"]
FEATURES = BASE_FEATURES + EXTRA_FEATURES
ALLOWED_GAMES = {"REG", "WC", "DIV", "CON", "SB"}
DEFAULT_OVERROUND = .04


def number(row: dict, key: str, default: float | None = None) -> float:
    raw = row.get(key)
    if raw in (None, "", "NA") and default is not None:
        return default
    value = float(raw)
    if not math.isfinite(value):
        raise ValueError(f"Nonfinite {key}")
    return value


def fair_odds(probability: float) -> int:
    if not math.isfinite(probability) or not 0 < probability < 1:
        raise ValueError("Probability must be between zero and one")
    # Conventional integer American odds; probabilities remain unrounded in storage.
    value = -100 * probability / (1 - probability) if probability >= .5 else 100 * (1 - probability) / probability
    return int(math.floor(value + .5)) if value >= 0 else -int(math.floor(-value + .5))


def offered_odds(probability: float, overround: float = DEFAULT_OVERROUND) -> int:
    """Symmetric probability-point margin; both sides sum to 1 + overround."""
    if not 0 <= overround <= .05 or not math.isfinite(overround):
        raise ValueError("Virtual margin must be between 0 and 5%")
    return fair_odds(probability + overround / 2)


def injury_summary(rows: list[dict]) -> dict[tuple[int, int, str], dict]:
    summary: dict[tuple[int, int, str], dict] = {}
    for row in rows:
        status = row.get("report_status", "").strip().lower()
        if not status:
            continue
        key = (int(row["season"]), int(row["week"]), canonical(row["team"]))
        item = summary.setdefault(key, {"out": 0., "questionable": 0., "qb_out": 0.})
        if status in {"out", "doubtful"}:
            item["out"] += 1 if status == "out" else .75
            if row.get("position", "").upper() == "QB":
                item["qb_out"] += 1 if status == "out" else .75
        else:
            item["questionable"] += 1
    return summary


def extra_vector(home_report: dict | None, away_report: dict | None,
                 home_qb: str | None, away_qb: str | None,
                 home_previous_qb: str | None, away_previous_qb: str | None) -> list[float]:
    home_report = home_report or {}
    away_report = away_report or {}
    changed = lambda current, previous: float(bool(current and previous and current != previous))
    return [home_report.get("out", 0.) - away_report.get("out", 0.),
            home_report.get("questionable", 0.) - away_report.get("questionable", 0.),
            home_report.get("qb_out", 0.) - away_report.get("qb_out", 0.),
            changed(home_qb, home_previous_qb) - changed(away_qb, away_previous_qb)]


def qb_id(value: str | None) -> str | None:
    return value if value and value not in {"NA", "None"} else None


@dataclass
class TeamState:
    rating: float = 1500.
    season: int = 0
    games: list[dict] = field(default_factory=list)

    def advance(self, season: int):
        if season > self.season:
            if self.season:
                self.rating = 1500 + (self.rating - 1500) * .75 ** (season - self.season)
            self.season = season

    def average(self, key: str, default: float = 0.) -> float:
        rows = [g for g in self.games[-12:] if g.get(key) is not None]
        weights = [.85 ** i * .5 ** (self.season - g["season"]) for i, g in enumerate(reversed(rows))]
        # Shrink small samples toward a neutral prior instead of treating one game as certainty.
        return (sum(w * g[key] for w, g in zip(weights, reversed(rows))) + 2 * default) / (sum(weights) + 2)


def feature_vector(home: TeamState, away: TeamState, neutral: bool, home_rest: float, away_rest: float) -> list[float]:
    return [home.rating - away.rating, float(not neutral), max(-14., min(14., home_rest - away_rest)),
            *[home.average(key, default) - away.average(key, default) for key, default in
              [("margin", 0.), ("epa", 0.), ("def_epa", 0.), ("pass_epa", 0.), ("rush_epa", 0.),
               ("cpoe", 0.), ("turnovers", .025), ("sack_rate", .06)]],
            float(sum(g.get("epa") is not None for g in home.games[-12:]) - sum(g.get("epa") is not None for g in away.games[-12:]))]


def stat_features(own: dict | None, opponent: dict | None) -> dict:
    if not own:
        return {key: None for key in ("epa", "def_epa", "pass_epa", "rush_epa", "cpoe", "turnovers", "sack_rate")}
    def offensive(row):
        dropbacks = number(row, "attempts") + number(row, "sacks_suffered")
        rushes = number(row, "carries")
        plays = max(1, dropbacks + rushes)
        return {
            "epa": (number(row, "passing_epa") + number(row, "rushing_epa")) / plays,
            "pass_epa": number(row, "passing_epa") / max(1, dropbacks),
            "rush_epa": number(row, "rushing_epa") / max(1, rushes),
            "cpoe": number(row, "passing_cpoe", 0.),
            "turnovers": (number(row, "passing_interceptions") + number(row, "fumbles_lost_total")) / plays,
            "sack_rate": number(row, "sacks_suffered") / max(1, dropbacks),
        }
    values = offensive(own)
    values["def_epa"] = offensive(opponent)["epa"] if opponent else None
    return values


def build_dataset(schedule: list[dict], stats: list[dict], as_of: date,
                  injuries: list[dict] | None = None):
    """Emit features before updating either team. Same-date results never feed each other."""
    stats_by_game = {(r["game_id"], canonical(r["team"])): r for r in stats}
    reports = injury_summary(injuries or [])
    games = []
    seen = set()
    for row in schedule:
        if row["game_id"] in seen:
            raise ValueError("Duplicate game ID in schedule")
        seen.add(row["game_id"])
        if row["game_type"] not in ALLOWED_GAMES or int(row["season"]) < 2016:
            continue
        # Date-only cutoff conservatively excludes all results from the current day.
        if row["gameday"] >= as_of.isoformat() or not row["home_score"] or not row["away_score"]:
            continue
        for key in ("home_score", "away_score"):
            score = number(row, key)
            if not 0 <= score <= 100 or score != int(score):
                raise ValueError("Invalid final score")
        games.append(row)
    games.sort(key=lambda r: (r["gameday"], r["game_id"]))
    states: dict[str, TeamState] = {}
    samples, stat_dates = [], []
    for _, same_day in groupby(games, key=lambda r: r["gameday"]):
        updates = []
        for row in same_day:
            season = int(row["season"])
            home_key, away_key = canonical(row["home_team"]), canonical(row["away_team"])
            home, away = states.setdefault(home_key, TeamState()), states.setdefault(away_key, TeamState())
            home.advance(season)
            away.advance(season)
            neutral = row.get("location") == "Neutral"
            vector = feature_vector(home, away, neutral, number(row, "home_rest", 7), number(row, "away_rest", 7))
            week = int(row.get("week") or row["game_id"].split("_")[1])
            home_report = reports.get((season, week, home_key))
            away_report = reports.get((season, week, away_key))
            home_qb, away_qb = qb_id(row.get("home_qb_id")), qb_id(row.get("away_qb_id"))
            last_home_qb = home.games[-1].get("qb_id") if home.games else None
            last_away_qb = away.games[-1].get("qb_id") if away.games else None
            vector += extra_vector(home_report, away_report, home_qb, away_qb, last_home_qb, last_away_qb)
            p = 1 / (1 + 10 ** (-(home.rating - away.rating + (0 if neutral else 55)) / 400))
            margin = number(row, "home_score") - number(row, "away_score")
            label = 1. if margin > 0 else 0. if margin < 0 else .5
            samples.append({"game_id": row["game_id"], "date": row["gameday"], "season": season, "week": week,
                            "x": vector, "y": label, "elo": p,
                            "qb_available": all((home_qb, away_qb, last_home_qb, last_away_qb)),
                            "injury_available": home_report is not None and away_report is not None})
            home_stats, away_stats = stats_by_game.get((row["game_id"], home_key)), stats_by_game.get((row["game_id"], away_key))
            if home_stats and away_stats:
                stat_dates.append(row["gameday"])
            updates.append((home, away, 20 * (label - p),
                            {"season": season, "date": row["gameday"], "margin": margin, "qb_id": home_qb, **stat_features(home_stats, away_stats)},
                            {"season": season, "date": row["gameday"], "margin": -margin, "qb_id": away_qb, **stat_features(away_stats, home_stats)}))
        for home, away, change, home_game, away_game in updates:
            home.rating += change
            away.rating -= change
            home.games.append(home_game)
            away.games.append(away_game)
    if not samples:
        raise ValueError("No completed training games before cutoff")
    return samples, states, max(stat_dates) if stat_dates else None


def fit_logistic(samples: list[dict], c: float, feature_count: int = len(BASE_FEATURES),
                 *, feature_indices: tuple[int, ...] | None = None) -> dict:
    binary = [s for s in samples if s["y"] != .5]
    indices = range(feature_count) if feature_indices is None else feature_indices
    x = np.asarray([[s["x"][index] for index in indices] for s in binary])
    y = np.asarray([s["y"] for s in binary])
    scaler = StandardScaler().fit(x)
    model = LogisticRegression(C=c, max_iter=2000, random_state=0).fit(scaler.transform(x), y)
    return {"kind": "logistic", "c": c, "mean": scaler.mean_.tolist(), "scale": scaler.scale_.tolist(),
            "weights": model.coef_[0].tolist(), "intercept": float(model.intercept_[0])}


def probability(model: dict, vector: list[float], injury_available: bool = False) -> float:
    if model["kind"] == "hybrid":
        selected = model["injury"] if injury_available and len(vector) == len(FEATURES) else model["base"]
        return probability(selected, vector)
    if model["kind"] == "elo":
        p = 1 / (1 + 10 ** (-(vector[0] + 55 * vector[1]) / 400))
    else:
        z = model["intercept"] + sum(w * (x - m) / s for x, m, s, w in zip(vector, model["mean"], model["scale"], model["weights"]))
        p = 1 / (1 + math.exp(-max(-35, min(35, z))))
    return max(.03, min(.97, p))


def metrics(y: list[float], p: list[float]) -> dict:
    return {"games": len(y), "accuracy": float(accuracy_score(y, [v >= .5 for v in p])),
            "brier": float(brier_score_loss(y, p)), "log_loss": float(log_loss(y, p, labels=[0, 1]))}


def evaluate(model: dict, samples: list[dict]) -> dict:
    binary = [s for s in samples if s["y"] != .5]
    return metrics([s["y"] for s in binary], [probability(model, s["x"], s["injury_available"]) for s in binary])


def train(schedule: list[dict], stats: list[dict], as_of: date,
          injuries: list[dict] | None = None, *, include_comparison: bool = False) -> dict:
    samples, states, stats_through = build_dataset(schedule, stats, as_of, injuries)
    last_season = max(s["season"] for s in samples)
    # The most recent completed NFL season is untouched by hyperparameter selection.
    season_now = as_of.year if as_of.month >= 7 else as_of.year - 1
    test_season = min(last_season, season_now - 1)
    validation_season = test_season - 1
    initial = [s for s in samples if s["season"] < validation_season]
    validation = [s for s in samples if s["season"] == validation_season]
    before_test = [s for s in samples if s["season"] < test_season]
    test = [s for s in samples if s["season"] == test_season]
    if len(initial) < 500 or len(test) < 200 or len(validation) < 200:
        raise ValueError("Need at least 500 training games and two later seasons with 200 games each")
    strengths = (.03, .1, 1., 10.)
    candidates = [{"kind": "elo"}, *[fit_logistic(initial, c) for c in strengths]]
    covered_initial = [s for s in initial if s["injury_available"]]
    covered_validation = [s for s in validation if s["injury_available"]]
    if len(covered_initial) >= 500 and len(covered_validation) >= 100:
        candidates.extend({"kind": "hybrid", "c": c, "base": fit_logistic(initial, c),
                           "injury": fit_logistic(covered_initial, c, len(FEATURES))}
                          for c in strengths)
    validation_results = [{"candidate": f"injury + QB logistic C={m['c']}" if m["kind"] == "hybrid" else
                           f"logistic C={m['c']}" if m["kind"] == "logistic" else "elo",
                           **evaluate(m, validation)} for m in candidates]
    winner = min(range(len(candidates)), key=lambda i: validation_results[i]["brier"])
    chosen = candidates[winner]
    def refit(rows):
        if chosen["kind"] == "elo":
            return chosen
        if chosen["kind"] == "logistic":
            return fit_logistic(rows, chosen["c"])
        return {"kind": "hybrid", "c": chosen["c"], "base": fit_logistic(rows, chosen["c"]),
                "injury": fit_logistic([s for s in rows if s["injury_available"]], chosen["c"], len(FEATURES))}
    test_model = refit(before_test)
    binary_train = [s for s in before_test if s["y"] != .5]
    home_rate = sum(s["y"] for s in binary_train) / len(binary_train)
    binary_test = [s for s in test if s["y"] != .5]
    probs = [probability(test_model, s["x"], s["injury_available"]) for s in binary_test]
    bins = []
    for lower, upper in [(0., .4), (.4, .5), (.5, .6), (.6, .7), (.7, 1.01)]:
        indices = [i for i, p in enumerate(probs) if lower <= p < upper]
        if indices:
            bins.append({"range": [lower, min(upper, 1.)], "games": len(indices),
                         "predicted": sum(probs[i] for i in indices) / len(indices),
                         "observed": sum(binary_test[i]["y"] for i in indices) / len(indices)})
    report = {"validation_season": validation_season, "test_season": test_season,
              "selected": validation_results[winner]["candidate"], "validation": validation_results,
              "test": evaluate(test_model, test), "elo_test": evaluate({"kind": "elo"}, test),
              "home_rate_baseline_test": metrics([s["y"] for s in binary_test], [home_rate] * len(binary_test)),
              "calibration": bins,
              "injury_coverage_test": sum(s["injury_available"] for s in binary_test),
              "limitations": ["Historical files contain revisions, not archived pregame snapshots.",
                              "Injury reports have a game week but no publication timestamp; evaluation assumes the final pregame report was available before kickoff.",
                              "Schedule-listed QBs are projected, not confirmed starters; weather and market odds are not model inputs.",
                              "Probabilities are conditional on a decisive result; ties refund wagers."]}
    current = [s for s in samples if s["season"] > test_season]
    if any(s["y"] != .5 for s in current):
        # Monitoring only: no choice of features or parameters is based on this score.
        current_model = refit([s for s in samples if s["season"] <= test_season])
        report["current_season_monitor"] = evaluate(current_model, current)
    reports = injury_summary(injuries or [])
    artifact = {"schema": 2, "name": "Sideline NFL Winner v2", "features": FEATURES,
                "model": refit(samples),
                "training_games": len(samples), "results_through": max(s["date"] for s in samples),
                "stats_through": stats_through, "season": last_season, "report": report,
                "injury_reports": {f"{season}:{week}:{team}": value for (season, week, team), value in reports.items() if season == last_season},
                "teams": {key: {"rating": state.rating, "season": state.season, "games": state.games[-12:]}
                          for key, state in sorted(states.items())}}
    artifact["version"] = hashlib.sha256(json.dumps(artifact, sort_keys=True).encode()).hexdigest()[:12]
    if include_comparison:
        from .comparison import fit_comparison
        variants = fit_comparison([s for s in samples if s["season"] < season_now])
        artifact["comparison"] = {
            "season": season_now,
            "variants": {name: variants[name] for name in ("base", "injury_qb")},
        }
    artifact["trained_at"] = datetime.now(timezone.utc).isoformat()
    return artifact


def prediction_inputs(artifact: dict, home_team: str, away_team: str, season: int, kickoff: date,
                      neutral: bool, home_rest: float, away_rest: float, week: int | None,
                      home_qb_id: str | None, away_qb_id: str | None) -> dict | None:
    if artifact["results_through"] >= kickoff.isoformat() or season < artifact["season"] or season > artifact["season"] + 1:
        return None
    keys = canonical(home_team), canonical(away_team)
    if any(key not in artifact["teams"] for key in keys):
        return None
    home, away = [TeamState(**artifact["teams"][key]) for key in keys]
    home.advance(season)
    away.advance(season)
    # Games farther ahead in the schedule use conservative normal rest assumptions.
    def rest(state, fallback):
        if state.games:
            gap = (kickoff - date.fromisoformat(state.games[-1]["date"])).days
            if gap <= 16:
                return gap
        return fallback
    vector = feature_vector(home, away, neutral, rest(home, home_rest), rest(away, away_rest))
    reports = artifact.get("injury_reports", {})
    home_report = reports.get(f"{season}:{week}:{keys[0]}") if week is not None else None
    away_report = reports.get(f"{season}:{week}:{keys[1]}") if week is not None else None
    current = qb_id(home_qb_id), qb_id(away_qb_id)
    previous = tuple(qb_id(state.games[-1].get("qb_id")) if state.games else None for state in (home, away))
    vector += extra_vector(home_report, away_report, *current, *previous)
    return {"x": vector, "injury_available": home_report is not None and away_report is not None,
            "qb_available": all((*current, *previous)), "current_qbs": current, "previous_qbs": previous,
            "home_report": home_report, "away_report": away_report}


def predict(artifact: dict, home_team: str, away_team: str, season: int, kickoff: date,
            neutral: bool = False, home_rest: float = 7, away_rest: float = 7,
            week: int | None = None, home_qb_id: str | None = None,
            away_qb_id: str | None = None, overround: float = DEFAULT_OVERROUND) -> dict | None:
    inputs = prediction_inputs(artifact, home_team, away_team, season, kickoff,
                               neutral, home_rest, away_rest, week, home_qb_id, away_qb_id)
    if inputs is None:
        return None
    p = probability(artifact["model"], inputs["x"], inputs["injury_available"])
    return {"home_probability": p, "away_probability": 1 - p,
            "home_odds": offered_odds(p, overround), "away_odds": offered_odds(1 - p, overround),
            "model_version": artifact["version"], "data_through": artifact["results_through"],
            "stats_through": artifact["stats_through"], "features": dict(zip(FEATURES, inputs["x"])),
            "injury_available": inputs["injury_available"],
            "margin_percent": overround * 100}


def save_artifact(artifact: dict, root: Path):
    root.mkdir(parents=True, exist_ok=True)
    content = json.dumps(artifact, indent=2, allow_nan=False)
    # Keep each model version for reproducibility; atomically update the active pointer.
    (root / f"winner-{artifact['version']}.json").write_text(content)
    temporary = root / "winner.tmp"
    temporary.write_text(content)
    temporary.replace(root / "winner.json")
