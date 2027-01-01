"""Bridge to the ml/ package."""

from datetime import timedelta

from sqlalchemy.orm import Session

from backend import crud
from backend.config import settings


def readings_for_ml(db: Session, station_id: str, until) -> list:
    """Last hour of stored readings in the format used by ml/."""
    rows = crud.get_readings_since(db, station_id, until - timedelta(minutes=settings.TREND_WINDOW_MINUTES), until)
    result, previous = [], None
    for row in rows:
        if row.pressure is None or row.humidity is None:
            continue  # failed sensor: the rain rules in alert_service still apply
        rain = row.rainfall_mm
        if rain is None:  # the station sent a rate, so convert it to an amount
            minutes = min((row.recorded_at - previous).total_seconds() / 60, 10) if previous else 0
            rain = row.rainfall_rate * minutes / 60
        previous = row.recorded_at
        result.append({
            "timestamp": row.recorded_at.isoformat() + "+00:00", "rain_mm": rain,
            "pressure_hpa": row.pressure, "humidity_pct": row.humidity,
        })
    return result


class MLPredictionClient:
    def assess(self, readings: list) -> dict:
        try:
            from ml.inference import assess  # trained model, when that module is installed
        except ImportError:
            from ml.cloudburst_predictor import predict_cloudburst as assess
        return assess(readings)

    async def predict_risk(self, sensor_readings: list) -> dict:
        return self.assess(sensor_readings)


ml_client = MLPredictionClient()
