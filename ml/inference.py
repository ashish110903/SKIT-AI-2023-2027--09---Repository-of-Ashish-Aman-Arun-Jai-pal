"""Run-time risk assessment: the rule-based predictor plus the exported model.

The model was trained on simulated data only, so it may raise an assessment to MODERATE
for attention but can never trigger a HIGH or CRITICAL level by itself.
"""

import json
import math
from datetime import timedelta
from functools import lru_cache
from pathlib import Path

from ml.cloudburst_predictor import parse_time, predict_cloudburst, recent_valid_readings
from ml.features.window_features import window_features

MODEL_PATH = Path(__file__).resolve().parent / "models" / "trained_logistic.json"
LEVELS = ["LOW", "MODERATE", "HIGH", "CRITICAL"]
HEAVY_RAIN_MODERATE, HEAVY_RAIN_HIGH = 50.0, 100.0  # mm/h, as in backend/config.py


@lru_cache(maxsize=1)
def load_model():
    try:
        return json.loads(MODEL_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def model_score(readings):
    """Model output from 0 to 1, or None without a model or enough readings."""
    model, features = load_model(), window_features(readings)
    if model is None or features is None:
        return None
    total = model["intercept"] + sum(
        c * (features[n] - m) / s
        for n, c, m, s in zip(model["features"], model["coefficients"], model["mean"], model["std"])
    )
    return 1.0 / (1.0 + math.exp(-max(-60.0, min(60.0, total))))


def _rate_15_minutes(readings):
    """mm/h over the last 15 minutes, as in the backend. An hourly average reacts too late."""
    rows = recent_valid_readings(readings)
    if not rows:
        return 0.0
    start = parse_time(rows[-1]["timestamp"]) - timedelta(minutes=15)
    return sum(r["rain_mm"] for r in rows if parse_time(r["timestamp"]) > start) * 4


def _apply_heavy_rain_rule(result, readings):
    """Very heavy rain counts by itself, also while the pressure sensor is not working."""
    rows = [r for r in readings if isinstance(r, dict)]
    result["pressure_missing"] = any(r.get("pressure_hpa") is None for r in rows)
    rate = _rate_15_minutes([{**r, "pressure_hpa": 1000.0} if r.get("pressure_hpa") is None else r for r in rows])
    level = "HIGH" if rate >= HEAVY_RAIN_HIGH else "MODERATE" if rate >= HEAVY_RAIN_MODERATE else "LOW"
    if LEVELS.index(level) > LEVELS.index(result["risk_level"]):
        result.update(risk_level=level, rainfall_rate=round(rate, 1), alert=f"{level}: Very heavy rain in the last 15 minutes.")


def assess(readings):
    result = predict_cloudburst(readings)
    if isinstance(readings, list):
        _apply_heavy_rain_rule(result, readings)
    score = model_score(readings) if isinstance(readings, list) else None
    flagged = score is not None and score >= load_model()["threshold"]
    if flagged and result["risk_level"] == "LOW":
        result.update(risk_level="MODERATE", alert="MODERATE: The experimental model flags this pattern.")
    result["model"] = {
        "score": None if score is None else round(score, 3), "flagged": flagged,
        "trained_on": "synthetic data only",
    }
    return result
