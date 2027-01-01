import math
from datetime import datetime, timedelta, timezone

import pytest

from ml.cloudburst_predictor import compute_rainfall_rate, detect_pressure_drop, predict_cloudburst
from ml.data.quality import clean_series
from ml.data.synthetic_series import make_dataset
from ml.eda.correlation_heatmap import compute_correlation_matrix
from ml.evaluation.lead_time import evaluate_lead_time_minutes
from ml.evaluation.metrics import classification_metrics
from ml.evaluation.roc_curve import calculate_auc
from ml.features.window_features import window_features
from ml.inference import assess, load_model, model_score
from ml.training.grid_search import run_grid_search

T0 = datetime(2027, 1, 1, tzinfo=timezone.utc)


def series(rain, pressure, humidity=80.0, step=5):
    return [{"timestamp": (T0 + timedelta(minutes=step * i)).isoformat(), "rain_mm": r, "pressure_hpa": p,
             "humidity_pct": humidity} for i, (r, p) in enumerate(zip(rain, pressure))]


def test_two_quick_tips_are_not_a_cloudburst():
    rows = series([0.28, 0.28], [800, 800], step=0.1)
    assert compute_rainfall_rate(rows) < 5


def test_slow_daily_pressure_change_is_not_a_sudden_drop():
    assert detect_pressure_drop(series([0] * 25, [800 - 0.25 * i for i in range(25)], step=60)) is False


def test_order_and_mixed_time_zones_do_not_change_the_result():
    rows = series([10] * 7, [800 - i for i in range(7)], 95)
    mixed = [dict(r) for r in reversed(rows)]
    mixed[0]["timestamp"] = mixed[0]["timestamp"].replace("+00:00", "")
    assert predict_cloudburst(mixed)["risk_level"] == predict_cloudburst(rows)["risk_level"] == "CRITICAL"


def test_quality_report_counts_each_fault():
    rows = series([1] * 4, [800, 801, 802, 803])
    rows += [dict(rows[0]), {**rows[1], "timestamp": "bad"}, {**rows[1], "rain_mm": math.nan},
             {**rows[1], "humidity_pct": 140}]
    clean, report = clean_series(rows)
    assert len(clean) == 4
    assert [report[k] for k in ("duplicates", "bad_timestamp", "missing", "out_of_range")] == [1, 1, 1, 1]


def test_features_use_only_the_last_hour():
    rows = series([50] + [1] * 13, [800] * 14)
    assert window_features(rows)["rain_60m"] <= 13
    assert window_features(rows[:1]) is None


def test_dataset_is_repeatable_and_has_overlapping_classes():
    first = make_dataset(60, 3)
    assert first == make_dataset(60, 3)
    assert {"cloudburst", "thunderstorm", "monsoon"} <= {r["kind"] for r in first}


def test_model_scores_heavy_onset_above_calm_weather():
    calm = model_score(series([0.1] * 13, [800] * 13, 60))
    onset = model_score(series([0.1] * 9 + [4, 8, 10, 12], [800 - 0.4 * i for i in range(13)], 96))
    assert 0 <= calm < load_model()["threshold"] <= onset <= 1


def test_model_alone_cannot_raise_a_high_level(monkeypatch):
    monkeypatch.setattr("ml.inference.model_score", lambda _: 0.999)
    result = assess(series([0.1] * 5, [800] * 5, 60))
    assert result["risk_level"] == "MODERATE" and result["model"]["flagged"]


def test_works_without_a_model_file(monkeypatch):
    monkeypatch.setattr("ml.inference.load_model", lambda: None)
    assert assess(series([0.1] * 5, [800] * 5, 60))["model"]["score"] is None


def test_metrics_are_calculated_from_data():
    assert calculate_auc([0, 0, 1, 1], [0.1, 0.4, 0.35, 0.8]) == pytest.approx(0.75)
    assert classification_metrics([1, 1, 0, 0], [1, 0, 1, 0])["precision"] == 0.5
    assert compute_correlation_matrix([[1, 2, 3], [3, 2, 1]])[0][1] == pytest.approx(-1)
    lead = evaluate_lead_time_minutes([T0, None], [T0 + timedelta(minutes=20), T0])
    assert lead["mean_lead_time_min"] == 20 and lead["missed"] == 1
    best = run_grid_search([(30, 6, 90, True), (25, 1, 50, False), (45, 2, 95, False)])
    assert best["best_rain_th"] in (20, 28, 40, 60) and 0 <= best["f2"] <= 1
