"""Features from the last hour of readings. Only past and present data is used."""

from datetime import timedelta

from ml.cloudburst_predictor import MIN_RATE_HOURS, parse_time, recent_valid_readings

FEATURES = ["rain_10m", "rain_30m", "rain_60m", "rain_acceleration", "pressure_change", "pressure_rate", "humidity"]


def window_features(readings):
    """Return a feature dict, or None when there are fewer than two valid readings."""
    rows = recent_valid_readings(readings)
    if len(rows) < 2:
        return None
    times = [parse_time(r["timestamp"]) for r in rows]
    end = times[-1]

    def rain(newest, oldest):
        low, high = end - timedelta(minutes=oldest), end - timedelta(minutes=newest)
        return sum(r["rain_mm"] for r, t in zip(rows, times) if low < t <= high)

    change = rows[-1]["pressure_hpa"] - rows[0]["pressure_hpa"]
    hours = max((end - times[0]).total_seconds() / 3600, MIN_RATE_HOURS)
    return {
        "rain_10m": rain(0, 10), "rain_30m": rain(0, 30), "rain_60m": rain(0, 60),
        "rain_acceleration": rain(0, 15) - rain(15, 30),
        "pressure_change": change, "pressure_rate": change / hours, "humidity": rows[-1]["humidity_pct"],
    }
