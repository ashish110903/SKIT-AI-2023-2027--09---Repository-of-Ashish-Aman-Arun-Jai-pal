from sqlalchemy.orm import Session

from backend.models.telemetry import TelemetryRecord


def create_telemetry_record(
    db: Session,
    station_id: str,
    rain: float,
    pres: float,
    temp: float,
    hum: float,
    timestamp=None,
):
    """Persist a validated telemetry reading to the database."""
    kwargs = {
        "station_id": station_id,
        "rainfall_mm": rain,
        "pressure_hpa": pres,
        "temperature_c": temp,
        "humidity_pct": hum,
    }
    if timestamp is not None:
        kwargs["timestamp"] = timestamp
    record = TelemetryRecord(**kwargs)
    db.add(record)
    db.commit()
    db.refresh(record)
    return record
