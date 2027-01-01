from datetime import datetime, timedelta, timezone
import math
from typing import Any, Dict, List, Tuple

RAINFALL_ANOMALY_THRESHOLD_MM = 28.0
PRESSURE_DROP_THRESHOLD_HPA = 5.0
HUMIDITY_HIGH_THRESHOLD = 88.0
WINDOW = timedelta(minutes=60)
MIN_RATE_HOURS = 0.25  # two bucket tips seconds apart are not a cloudburst


def parse_time(text: str) -> datetime:
    """Parse an ISO time. Times without a zone are read as UTC."""
    value = datetime.fromisoformat(text)
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def _to_finite_float(value: Any) -> float | None:
    """Convert value to a finite float, returning None for missing/NaN/Inf."""
    if value is None or isinstance(value, bool):
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    return num if math.isfinite(num) else None


def validate_reading(reading: Any) -> Tuple[Dict[str, Any] | None, str | None]:
    """Validate and sanitize a single sensor reading dictionary."""
    if not isinstance(reading, dict):
        return None, "Reading must be a dictionary."

    ts_raw = reading.get("timestamp")
    if not isinstance(ts_raw, str):
        return None, "Missing or non-string timestamp."
    try:
        datetime.fromisoformat(ts_raw)
    except ValueError:
        return None, f"Invalid ISO timestamp: {ts_raw}"

    rain = _to_finite_float(reading.get("rain_mm"))
    if rain is None or rain < 0.0:
        return None, "Invalid or negative rain_mm."

    pressure = _to_finite_float(reading.get("pressure_hpa"))
    if pressure is None or not (300.0 <= pressure <= 1100.0):
        return None, "Invalid or out-of-range pressure_hpa."

    hum_raw = reading.get("humidity_pct", 0.0)
    humidity = _to_finite_float(hum_raw)
    if humidity is None or not (0.0 <= humidity <= 100.0):
        humidity = 0.0

    return {
        "timestamp": ts_raw,
        "rain_mm": rain,
        "pressure_hpa": pressure,
        "humidity_pct": humidity,
    }, None


def recent_valid_readings(readings: list) -> list:
    """Valid readings from the last hour of the series, in time order."""
    valid = [clean for clean, _ in map(validate_reading, readings) if clean is not None]
    valid.sort(key=lambda r: parse_time(r["timestamp"]))
    if not valid:
        return []
    start = parse_time(valid[-1]["timestamp"]) - WINDOW
    return [r for r in valid if parse_time(r["timestamp"]) >= start]


def compute_rainfall_rate(readings: list) -> float:
    valid = recent_valid_readings(readings)
    if len(valid) < 2:
        return 0.0
    span = parse_time(valid[-1]["timestamp"]) - parse_time(valid[0]["timestamp"])
    return sum(r["rain_mm"] for r in valid) / max(span.total_seconds() / 3600.0, MIN_RATE_HOURS)


def detect_pressure_drop(readings: list) -> bool:
    valid = recent_valid_readings(readings)
    if len(valid) < 2:
        return False
    return (valid[0]["pressure_hpa"] - min(r["pressure_hpa"] for r in valid)) >= PRESSURE_DROP_THRESHOLD_HPA


def predict_cloudburst(readings: list) -> dict:
    if not isinstance(readings, list) or not readings:
        return {
            "risk_level": "LOW",
            "rainfall_rate": 0.0,
            "pressure_drop": False,
            "alert": "No data received.",
            "valid_readings": 0,
            "skipped_readings": 0,
            "warnings": [],
        }

    valid: List[Dict[str, Any]] = []
    warnings: List[str] = []
    for idx, item in enumerate(readings):
        clean, err = validate_reading(item)
        if clean is not None:
            valid.append(clean)
        else:
            warnings.append(f"Index {idx}: {err}")

    if not valid:
        return {
            "risk_level": "LOW",
            "rainfall_rate": 0.0,
            "pressure_drop": False,
            "alert": "No valid sensor readings available.",
            "valid_readings": 0,
            "skipped_readings": len(readings),
            "warnings": warnings,
        }

    rate = compute_rainfall_rate(valid)
    drop = detect_pressure_drop(valid)
    humidity = float(recent_valid_readings(valid)[-1]["humidity_pct"])

    score = 0
    if rate >= RAINFALL_ANOMALY_THRESHOLD_MM:
        score += 2
    if drop:
        score += 2
    if humidity >= HUMIDITY_HIGH_THRESHOLD:
        score += 1

    if score >= 4:
        risk, alert = "CRITICAL", f"CRITICAL: Cloudburst imminent! Rain={rate:.1f}mm/hr"
    elif score == 3:
        risk, alert = "HIGH", f"HIGH RISK: Heavy downpour. Rain={rate:.1f}mm/hr"
    elif score == 2:
        risk, alert = "MODERATE", f"MODERATE: Rain={rate:.1f}mm/hr"
    else:
        risk, alert = "LOW", "LOW: Conditions normal."

    return {
        "risk_level": risk,
        "rainfall_rate": round(rate, 2),
        "pressure_drop": drop,
        "alert": alert,
        "valid_readings": len(valid),
        "skipped_readings": len(readings) - len(valid),
        "warnings": warnings,
    }
