"""Shared model variants for retrospective and prospective evaluation."""
import hashlib
import json

from .model import BASE_FEATURES, EXTRA_FEATURES, fit_logistic, metrics, probability

REGULARIZATION = 0.03
VARIANTS = {
    "elo": ("Elo", (), ()),
    "base": ("Base logistic", (), ()),
    "injury": ("Base + injuries", tuple(EXTRA_FEATURES[:3]), ("injury_available",)),
    "qb": ("Base + QB change", (EXTRA_FEATURES[3],), ("qb_available",)),
    "injury_qb": ("Base + injuries + QB change", tuple(EXTRA_FEATURES), ("injury_available", "qb_available")),
}


def fit_comparison(samples: list[dict]) -> dict:
    """Fit only on the supplied seasons. Keep model weights fixed for the test season."""
    fields = BASE_FEATURES + EXTRA_FEATURES
    comparison = {}
    for name, (_, extra, required) in VARIANTS.items():
        indices = tuple(fields.index(field) for field in (*BASE_FEATURES, *extra))
        covered = [s for s in samples if s["y"] != .5 and all(s[key] for key in required)]
        model = {"kind": "elo"} if name == "elo" else None
        if name != "elo" and {s["y"] for s in covered} == {0., 1.}:
            model = fit_logistic(covered, REGULARIZATION, feature_indices=indices)
        version = hashlib.sha256(json.dumps([indices, model], sort_keys=True).encode()).hexdigest()[:12] if model else None
        comparison[name] = {
            "indices": indices, "model": model, "version": version, "training_games": len(covered),
            "training_through": max((s["date"] for s in covered), default=None),
        }
    if comparison["base"]["model"] is None:
        raise ValueError("Comparison needs earlier games with both home and away wins")
    return comparison


def compare_sample(variants: dict, sample: dict) -> dict:
    results = {}
    for name, variant in variants.items():
        required = VARIANTS[name][2]
        use_variant = variant["model"] is not None and all(sample[key] for key in required)
        source = variant if use_variant else variants["base"]
        vector = [sample["x"][index] for index in source["indices"]]
        results[name] = {
            "home_probability": probability(source["model"], vector),
            "version": source["version"],
            "fallback": not use_variant,
        }
    return results


def score_predictions(rows: list[dict], names: tuple[str, ...]) -> dict:
    decisive = [row for row in rows if row["outcome"] in (0., 1.)]
    if not decisive:
        return {}
    actual = [row["outcome"] for row in decisive]
    scores = {}
    for name in names:
        predictions = [row["predictions"][name] for row in decisive]
        probs = [p["home_probability"] for p in predictions]
        bins = [[] for _ in range(10)]
        for p, y in zip(probs, actual):
            bins[min(int(p * 10), 9)].append((p, y))
        scores[name] = {
            **metrics(actual, probs),
            "fallback_games": sum(p["fallback"] for p in predictions),
            "calibration": [
                {"lower": i / 10, "upper": (i + 1) / 10, "games": len(group),
                 "predicted": sum(p for p, _ in group) / len(group),
                 "observed": sum(y for _, y in group) / len(group)}
                for i, group in enumerate(bins) if group
            ],
        }
    for score in scores.values():
        score["brier_delta_vs_base"] = score["brier"] - scores["base"]["brier"]
    return scores
