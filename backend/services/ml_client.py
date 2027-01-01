"""Bridge to the ml/ package."""

from datetime import timedelta

from sqlalchemy.orm import Session

from backend import crud
from backend.config import settings


def readings_for_ml(db: Session, station_id: str, until) -> list:
    """Last hour of stored readings in the format used by ml/. Values of a failed sensor are None."""
    rows = crud.get_readings_since(db, station_id, until - timedelta(minutes=settings.TREND_WINDOW_MINUTES), until)
    result = []
    for row in rows:
        result.append({
            "timestamp": row.recorded_at.isoformat() + "+00:00", "rain_mm": row.rainfall_mm or 0.0,
            "pressure_hpa": row.pressure, "humidity_pct": row.humidity,
        })
    return result


class MLPredictionClient:
    def assess(self, readings: list) -> dict:
        try:
            from ml.inference import assess  # trained model, when that module is installed
        except ImportError:
            from ml.cloudburst_predictor import predict_cloudburst as assess
            readings = [r for r in readings if r["pressure_hpa"] is not None and r["humidity_pct"] is not None]
        return assess(readings)

    async def predict_risk(self, sensor_readings: list) -> dict:
        return self.assess(sensor_readings)


ml_client = MLPredictionClient()
