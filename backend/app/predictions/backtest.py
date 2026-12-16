"""Replay completed NFL seasons from cached data and write an evaluation report."""
import argparse
import csv
import hashlib
import json
from datetime import date
from html import escape
from pathlib import Path

from .comparison import REGULARIZATION, VARIANTS, compare_sample, fit_comparison, score_predictions
from .data import INJURY_COLUMNS, SCHEDULE_COLUMNS, STAT_COLUMNS, data_dir, read_csv
from .model import build_dataset

LIMITATIONS = [
    "Historical nflverse files may contain revisions. Game-week injury reports lack publication timestamps, "
    "and historical schedule QB values may reflect the actual starter rather than what was listed before kickoff.",
    "This replay uses only earlier game dates for rolling results and stats, but cannot reconstruct release delays.",
    "Teams need a reported status for both injury summaries and current and previous QB IDs for both QB inputs. "
    "Enhanced variants train on games where their inputs exist and fall back to the full base model otherwise.",
    "The 2024 and 2025 seasons already informed prior model development. This comparison is exploratory.",
]


def replay(samples: list[dict], seasons: list[int]) -> tuple[list[dict], dict]:
    all_predictions, fits, per_season = [], {}, {}
    for season in seasons:
        earlier = [s for s in samples if s["season"] < season]
        variants = fit_comparison(earlier)
        fits[season] = {name: {key: fit[key] for key in ("version", "training_games", "training_through")}
                        for name, fit in variants.items()}
        rows = []
        for sample in samples:
            if sample["season"] != season:
                continue
            row = {key: sample[key] for key in ("game_id", "date", "season", "week", "injury_available", "qb_available")}
            row["outcome"] = sample["y"]
            row["predictions"] = compare_sample(variants, sample)
            rows.append(row)
        if sum(row["outcome"] in (0., 1.) for row in rows) < 250:
            raise ValueError(f"{season} has fewer than 250 decisive games in the cached schedule")
        per_season[season] = summarize(rows)
        all_predictions.extend(rows)
    return all_predictions, {"overall": summarize(all_predictions), "seasons": per_season, "fits": fits}


def summarize(rows: list[dict]) -> dict:
    decisive = [row for row in rows if row["outcome"] in (0., 1.)]
    covered = [row for row in decisive if row["injury_available"] and row["qb_available"]]
    return {
        "decisive_games": len(decisive),
        "ties": len(rows) - len(decisive),
        "coverage": {"injury": sum(row["injury_available"] for row in decisive),
                     "qb": sum(row["qb_available"] for row in decisive), "both": len(covered)},
        "all_games": score_predictions(decisive, tuple(VARIANTS)),
        "both_available": score_predictions(covered, tuple(VARIANTS)),
    }


def write_predictions(path: Path, rows: list[dict]) -> None:
    flat = []
    for row in rows:
        entry = {key: value for key, value in row.items() if key != "predictions"}
        for name, prediction in row["predictions"].items():
            entry.update({f"{name}_{key}": value for key, value in prediction.items()})
        flat.append(entry)
    with path.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(flat[0]))
        writer.writeheader()
        writer.writerows(flat)


def write_calibration(path: Path, scores: dict) -> None:
    left, top, size = 65, 47, 330
    bottom = top + size
    colors = ("#636570", "#1669b6", "#087057", "#974700", "#8f3680")
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 740 444" role="img" aria-labelledby="title desc">',
             '<title id="title">NFL probability calibration</title>',
             '<desc id="desc">Observed home win frequency versus predicted home win probability by model. '
             'Perfect calibration follows the dashed diagonal.</desc>',
             '<rect width="740" height="444" fill="#fff"/>',
             '<g font-family="system-ui, sans-serif" font-size="13" fill="#242633">',
             '<text x="65" y="27" font-size="18">Home win calibration · all decisive games</text>']
    for tick in range(0, 101, 20):
        x, y = left + size * tick / 100, bottom - size * tick / 100
        parts.extend([f'<path d="M {left} {y} H {left+size} M {x} {top} V {bottom}" stroke="#e0e2e7"/>',
                      f'<text x="{x}" y="{bottom+20}" text-anchor="middle">{tick}%</text>',
                      f'<text x="{left-8}" y="{y+4}" text-anchor="end">{tick}%</text>'])
    parts.extend([f'<path d="M {left} {bottom} L {left+size} {top}" stroke="#444" stroke-dasharray="5 4"/>',
                  '<text x="230" y="426" text-anchor="middle">Mean predicted probability</text>',
                  '<text transform="translate(15 212) rotate(-90)" text-anchor="middle">Observed frequency</text>'])
    for i, ((name, (label, _, _)), color) in enumerate(zip(VARIANTS.items(), colors)):
        bins = scores[name]["calibration"]
        points = [(left + size * b["predicted"], bottom - size * b["observed"]) for b in bins]
        polyline = " ".join(f"{x:.2f},{y:.2f}" for x, y in points)
        parts.append(f'<polyline points="{polyline}" fill="none" stroke="{color}" stroke-width="2"/>')
        for (x, y), bucket in zip(points, bins):
            parts.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="3" fill="{color}">'
                         f'<title>{escape(label)}, {bucket["games"]} games: '
                         f'{bucket["predicted"]:.1%} predicted, {bucket["observed"]:.1%} observed</title></circle>')
        y = top + 18 + i * 27
        parts.append(f'<path d="M 423 {y} h 20" stroke="{color}" stroke-width="2"/>'
                     f'<text x="451" y="{y+4}">{escape(label)}</text>')
    parts.append('</g></svg>')
    path.write_text("\n".join(parts), encoding="utf-8")


def run(first: int, last: int, root: Path, output: Path) -> dict:
    if first < 2019 or last < first:
        raise ValueError("Choose an ordered test range starting in 2019 or later")
    if last > date.today().year or date(last + 1, 3, 1) > date.today():
        raise ValueError("The last test season must be complete")
    cutoff = date(last + 1, 7, 1)
    hashes = {}

    def load(name, columns):
        raw = (root / name).read_bytes()
        hashes[name] = hashlib.sha256(raw).hexdigest()
        return read_csv(raw.decode("utf-8-sig"), columns)

    schedule = [row for row in load("games.csv", SCHEDULE_COLUMNS) if 2016 <= int(row["season"]) <= last]
    stats, injuries = [], []
    for season in range(2016, last + 1):
        stats.extend(load(f"stats_team_week_{season}.csv", STAT_COLUMNS))
        injuries.extend(load(f"injuries_{season}.csv", INJURY_COLUMNS))
    samples, _, _ = build_dataset(schedule, stats, cutoff, injuries)
    rows, report = replay(samples, list(range(first, last + 1)))
    report.update({"input_sha256": hashes, "cutoff_exclusive": cutoff.isoformat(),
                   "regularization_c": REGULARIZATION, "limitations": LIMITATIONS})
    output.mkdir(parents=True, exist_ok=True)
    write_predictions(output / "predictions.csv", rows)
    (output / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    write_calibration(output / "calibration.svg", report["overall"]["all_games"])
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--first-season", type=int, default=2021)
    parser.add_argument("--last-season", type=int, default=2025)
    parser.add_argument("--output", type=Path, default=data_dir().parent / "evaluation" / "historical")
    args = parser.parse_args()
    try:
        report = run(args.first_season, args.last_season, data_dir(), args.output)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Backtest failed: {error}\n")
    print("Season   Games " + " ".join(f"{name:>10}" for name in VARIANTS))
    for season, result in [*report["seasons"].items(), ("Overall", report["overall"])]:
        scores = result["all_games"]
        print(f"{str(season):8} {result['decisive_games']:5} " +
              " ".join(f"{scores[name]['brier']:10.4f}" for name in VARIANTS))
    print(f"Brier scores above (lower is better). Reports: {args.output.resolve()}")


if __name__ == "__main__":
    main()
