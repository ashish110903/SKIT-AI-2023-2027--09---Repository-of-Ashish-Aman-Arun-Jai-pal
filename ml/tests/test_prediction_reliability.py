import math
import pytest
from fastapi import HTTPException

from ml.api.prediction_server import predict
from ml.cloudburst_predictor import (
    compute_rainfall_rate,
    detect_pressure_drop,
    predict_cloudburst,
    validate_reading,
)


def synthetic_normal_readings():
    return [
        {
            "timestamp": "2026-12-30T10:00:00+00:00",
            "rain_mm": 1.0,
            "pressure_hpa": 1008.0,
            "humidity_pct": 65.0,
        },
        {
            "timestamp": "2026-12-30T11:00:00+00:00",
            "rain_mm": 2.0,
            "pressure_hpa": 1007.5,
            "humidity_pct": 68.0,
        },
    ]


def test_handles_missing_and_nan_features_safely():
    readings = [
        {"timestamp": "2026-12-30T10:00:00+00:00", "rain_mm": math.nan, "pressure_hpa": 1005.0},
        {"timestamp": "2026-12-30T10:30:00+00:00", "rain_mm": 5.0, "pressure_hpa": 1004.0},
        {"timestamp": "bad-ts", "rain_mm": 10.0, "pressure_hpa": 1000.0},
    ]
    res = predict_cloudburst(readings)
    assert res["valid_readings"] == 1
    assert res["skipped_readings"] == 2
    assert res["risk_level"] == "LOW"
    assert len(res["warnings"]) == 2


def test_rejects_negative_rainfall_and_invalid_pressure():
    clean, err = validate_reading(
        {"timestamp": "2026-12-30T10:00:00+00:00", "rain_mm": -5.0, "pressure_hpa": 1000.0}
    )
    assert clean is None
    assert "rain_mm" in err

    clean2, err2 = validate_reading(
        {"timestamp": "2026-12-30T10:00:00+00:00", "rain_mm": 2.0, "pressure_hpa": 1500.0}
    )
    assert clean2 is None
    assert "pressure_hpa" in err2


def test_synthetic_cloudburst_threshold_behavior():
    extreme = [
        {
            "timestamp": "2026-12-30T10:00:00+00:00",
            "rain_mm": 20.0,
            "pressure_hpa": 1005.0,
            "humidity_pct": 92.0,
        },
        {
            "timestamp": "2026-12-30T11:00:00+00:00",
            "rain_mm": 25.0,
            "pressure_hpa": 996.0,
            "humidity_pct": 95.0,
        },
    ]
    res = predict_cloudburst(extreme)
    assert res["risk_level"] == "CRITICAL"
    assert res["pressure_drop"] is True
    assert res["rainfall_rate"] >= 28.0


def test_all_invalid_readings_returns_safe_low_fallback():
    res = predict_cloudburst([{"rain_mm": None}, "not-a-dict"])
    assert res["valid_readings"] == 0
    assert res["skipped_readings"] == 2
    assert res["risk_level"] == "LOW"


def test_prediction_server_raises_422_on_empty_or_invalid():
    with pytest.raises(HTTPException) as exc1:
        predict([])
    assert exc1.value.status_code == 422

    with pytest.raises(HTTPException) as exc2:
        predict([{"timestamp": "invalid", "rain_mm": -1, "pressure_hpa": 9999}])
    assert exc2.value.status_code == 422

    ok = predict(synthetic_normal_readings())
    assert ok["risk_level"] == "LOW"
    assert compute_rainfall_rate(synthetic_normal_readings()) == 3.0
    assert detect_pressure_drop(synthetic_normal_readings()) is False
