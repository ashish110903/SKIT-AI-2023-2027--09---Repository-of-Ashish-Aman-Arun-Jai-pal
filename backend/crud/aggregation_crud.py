"""Hourly totals calculated by the database."""

from datetime import datetime, timedelta

from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.models import SensorReading


def hourly_summary(db: Session, station_id: str, since: datetime) -> list[dict]:
    """One row for each UTC hour that has readings, oldest first."""
    if db.get_bind().dialect.name == "sqlite":
        hour = func.strftime("%Y-%m-%d %H:00:00", SensorReading.recorded_at)
    else:
        hour = func.date_trunc("hour", SensorReading.recorded_at)
    rows = (
        db.query(
            hour.label("hour"), func.count(SensorReading.id), func.sum(SensorReading.rainfall_mm),
            func.max(SensorReading.rainfall_rate), func.min(SensorReading.pressure), func.max(SensorReading.pressure),
        )
        .filter(SensorReading.station_id == station_id, SensorReading.recorded_at >= since)
        .group_by(hour).order_by(hour).all()
    )
    return [
        {
            "hour": value if isinstance(value, datetime) else datetime.fromisoformat(value),
            "readings": count, "rain_mm": round(rain or 0.0, 2), "max_rain_rate": peak,
            "min_pressure": low, "max_pressure": high,
        }
        for value, count, rain, peak, low, high in rows
    ]


def start_of_period(now: datetime, hours: int) -> datetime:
    """The start of the first whole hour, so that the oldest bar is not cut short."""
    return now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=hours - 1)
