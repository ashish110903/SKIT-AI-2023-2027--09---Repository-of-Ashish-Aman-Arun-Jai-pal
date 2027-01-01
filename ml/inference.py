"""Run-time risk assessment: the rule-based predictor plus the exported model.

The model was trained on simulated data only, so it may raise an assessment to MODERATE
for attention but can never trigger a HIGH or CRITICAL level by itself.
"""

import json
import math
from functools import lru_cache
from pathlib import Path

from ml.cloudburst_predictor import predict_cloudburst
from ml.features.window_features import window_features

MODEL_PATH = Path(__file__).resolve().parent / "models" / "trained_logistic.json"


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


def assess(readings):
    result = predict_cloudburst(readings)
    score = model_score(readings) if isinstance(readings, list) else None
    flagged = score is not None and score >= load_model()["threshold"]
    if flagged and result["risk_level"] == "LOW":
        result.update(risk_level="MODERATE", alert="MODERATE: The experimental model flags this pattern.")
    result["model"] = {
        "score": None if score is None else round(score, 3), "flagged": flagged,
        "trained_on": "synthetic data only",
    }
    return result
