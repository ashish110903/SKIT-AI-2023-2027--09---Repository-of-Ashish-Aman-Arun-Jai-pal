"""Train, compare and export the cloudburst onset model.

Run from the repository root:  python -m ml.training.train_model
Needs numpy and scikit-learn. The exported JSON is used at run time without either.

Question: from the last hour of readings, will a cloudburst start within 30 minutes, or is
one already in its first 15 minutes? Episodes never cross the train, validation and test sets.
"""

import json
from datetime import timedelta
from itertools import groupby
from pathlib import Path

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score

from ml.cloudburst_predictor import parse_time, predict_cloudburst
from ml.data.quality import clean_series
from ml.data.synthetic_series import make_dataset
from ml.evaluation.metrics import classification_metrics
from ml.features.window_features import FEATURES, window_features

MODEL_PATH = Path(__file__).resolve().parents[1] / "models" / "trained_logistic.json"
REPORT_PATH = Path(__file__).resolve().parents[1] / "evaluation" / "synthetic_results.json"
LEAD = timedelta(minutes=30)
GRACE = timedelta(minutes=15)
MIN_PRECISION = 0.6


def cloudburst_onset(rows, times):
    """Start of the first hour holding at least 100 mm, or None."""
    for i, start in enumerate(times):
        if sum(r["rain_mm"] for r, t in zip(rows[i:], times[i:]) if t < start + timedelta(hours=1)) >= 100:
            heavy = [t for r, t in zip(rows[i:], times[i:]) if r["rain_mm"] * 12 >= 60]
            return heavy[0] if heavy else start
    return None


def build_samples(rows):
    x, y, groups, times_out, onsets, rule = [], [], [], [], {}, []
    for episode, items in groupby(rows, key=lambda r: r["episode"]):
        series = list(items)
        times = [parse_time(r["timestamp"]) for r in series]
        onset = cloudburst_onset(series, times)
        onsets[episode] = onset
        for i in range(6, len(series)):
            now = times[i]
            if onset and now > onset + GRACE:
                break  # the event is already obvious; counting it would flatter the scores
            past = [r for r, t in zip(series[max(0, i - 12): i + 1], times[max(0, i - 12): i + 1])]
            features = window_features(past)
            if features is None:
                continue
            x.append([features[name] for name in FEATURES])
            y.append(int(onset is not None and now >= onset - LEAD))
            groups.append(episode)
            times_out.append(now)
            rule.append(int(predict_cloudburst(past)["risk_level"] in ("HIGH", "CRITICAL")))
    return np.array(x), np.array(y), np.array(groups), times_out, onsets, np.array(rule)


def pick_threshold(y, scores):
    """Highest recall that keeps validation precision at MIN_PRECISION; else the best F2."""
    options = [(classification_metrics(y, scores >= t), float(t)) for t in np.linspace(0.02, 0.98, 97)]
    good = [o for o in options if o[0]["precision"] >= MIN_PRECISION]
    if good:
        return max(good, key=lambda o: (o[0]["recall"], o[1]))[1]
    return max(options, key=lambda o: o[0]["f2"])[1]


def event_results(predicted, groups, times, onsets):
    """Per-event detection, lead time and false alarms, which matter more than per-row scores."""
    leads, missed, false_episodes, quiet = [], 0, 0, 0
    for episode in np.unique(groups):
        index = np.flatnonzero(groups == episode)
        hits, onset = [times[i] for i in index if predicted[i]], onsets[episode]
        if onset is None:
            quiet += 1
            false_episodes += bool(hits)
            continue
        hits = [t for t in hits if t >= onset - LEAD]
        if hits:
            leads.append((onset - hits[0]).total_seconds() / 60)
        else:
            missed += 1
    return {
        "cloudburst_events": len(leads) + missed, "detected": len(leads), "missed": missed,
        "detected_before_onset": sum(v > 0 for v in leads),
        "median_lead_minutes": round(float(np.median(leads)), 1) if leads else None,
        "quiet_episodes": quiet, "quiet_episodes_with_false_alarm": false_episodes,
    }


def make_models(seed):
    return {
        "logistic_regression": LogisticRegression(class_weight="balanced", max_iter=2000, C=1.0),
        "random_forest": RandomForestClassifier(
            n_estimators=150, min_samples_leaf=10, class_weight="balanced_subsample", random_state=seed, n_jobs=2
        ),
    }


def cross_validate(x, y, groups, times, onsets, rule, seed, folds=5):
    """Every episode is tested once, by a model that never saw it. Gives far more test events than one split."""
    predicted = {name: np.zeros(len(y), dtype=int) for name in ("logistic_regression", "random_forest")}
    per_fold = {name: [] for name in predicted}
    for fold in range(folds):
        test, valid = groups % folds == fold, groups % folds == (fold + 1) % folds
        train = ~test & ~valid
        mean, std = x[train].mean(axis=0), x[train].std(axis=0)
        z = (x - mean) / np.where(std == 0, 1.0, std)
        for name, model in make_models(seed).items():
            model.fit(z[train], y[train])
            threshold = pick_threshold(y[valid], model.predict_proba(z[valid])[:, 1])
            predicted[name][test] = model.predict_proba(z[test])[:, 1] >= threshold
            per_fold[name].append(classification_metrics(y[test], predicted[name][test])["f1"])
    predicted["rule_based"] = rule
    report = {}
    for name, values in predicted.items():
        report[name] = {**classification_metrics(y, values == 1), **event_results(values == 1, groups, times, onsets)}
        if name in per_fold:
            report[name]["f1_by_fold"] = per_fold[name]
    return report


def run(episodes=600, seed=7):
    rows, quality = clean_series(make_dataset(episodes, seed))
    x, y, groups, times, onsets, rule = build_samples(rows)
    train, valid = groups < episodes * 0.6, (groups >= episodes * 0.6) & (groups < episodes * 0.8)
    test = groups >= episodes * 0.8
    mean, std = x[train].mean(axis=0), x[train].std(axis=0)
    std[std == 0] = 1.0
    z = (x - mean) / std

    logistic, forest = (model.fit(z[train], y[train]) for model in make_models(seed).values())

    results = {}
    test_times = [t for t, keep in zip(times, test) if keep]
    for name, model in (("logistic_regression", logistic), ("random_forest", forest)):
        threshold = pick_threshold(y[valid], model.predict_proba(z[valid])[:, 1])
        scores = model.predict_proba(z[test])[:, 1]
        results[name] = {
            "threshold": round(threshold, 2), **classification_metrics(y[test], scores >= threshold),
            "roc_auc": round(float(roc_auc_score(y[test], scores)), 3),
            "average_precision": round(float(average_precision_score(y[test], scores)), 3),
            **event_results(scores >= threshold, groups[test], test_times, onsets),
        }
    results["rule_based"] = {
        **classification_metrics(y[test], rule[test] == 1),
        **event_results(rule[test] == 1, groups[test], test_times, onsets),
    }
    importance = permutation_importance(
        logistic, z[test], y[test], scoring="average_precision", n_repeats=5, random_state=seed
    )
    report = {
        "data": "SYNTHETIC - simulated series, not weather observations",
        "seed": seed, "episodes": episodes, "data_quality": quality,
        "samples": {"train": int(train.sum()), "validation": int(valid.sum()), "test": int(test.sum())},
        "positive_share_test": round(float(y[test].mean()), 4),
        "results_on_test_set": results,
        "cross_validation": cross_validate(x, y, groups, times, onsets, rule, seed),
        "permutation_importance": {n: round(float(v), 4) for n, v in zip(FEATURES, importance.importances_mean)},
    }
    model = {
        "type": "logistic_regression", "trained_on": "synthetic data only", "seed": seed, "features": FEATURES,
        "mean": [round(float(v), 6) for v in mean], "std": [round(float(v), 6) for v in std],
        "coefficients": [round(float(v), 6) for v in logistic.coef_[0]],
        "intercept": round(float(logistic.intercept_[0]), 6),
        "threshold": results["logistic_regression"]["threshold"],
    }
    return model, report


if __name__ == "__main__":
    trained, summary = run()
    MODEL_PATH.write_text(json.dumps(trained, indent=2) + "\n", encoding="utf-8", newline="\n")
    REPORT_PATH.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(summary, indent=2))
