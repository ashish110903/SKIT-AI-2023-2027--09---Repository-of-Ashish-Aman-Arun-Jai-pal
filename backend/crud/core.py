"""
Cloudburst Early Warning & Alarm System - CRUD Database Repositories
Author: Ashish Sharma (Backend Lead)
Project ID: SKIT/AI/2023-2027/09
"""

from sqlalchemy.orm import Session
from datetime import datetime
from backend.config import settings
from backend.models import SensorReading, Station, AlertRecord
from backend.timeutil import utcnow

def ensure_station(db: Session, station_id: str) -> Station:
    """Returns the station, registering it on first contact."""
    station = db.get(Station, station_id)
    if station is None:
        known = settings.MONITORED_STATIONS.get(station_id, {})
        station = Station(
            id=station_id,
            name=known.get("name", station_id),
            altitude_m=known.get("altitude_m"),
            latitude=known.get("lat"),
            longitude=known.get("lon"),
        )
        db.add(station)
        db.flush()
    return station

def get_readings_since(db: Session, station_id: str, since: datetime, until: datetime):
    """Readings in a time window, oldest first."""
    return db.query(SensorReading)\
             .filter(SensorReading.station_id == station_id,
                     SensorReading.recorded_at >= since,
                     SensorReading.recorded_at <= until)\
             .order_by(SensorReading.recorded_at)\
             .all()

def get_latest_reading(db: Session, station_id: str) -> SensorReading:
    """Retrieves the most recent sensor measurement for a given station."""
    return db.query(SensorReading)\
             .filter(SensorReading.station_id == station_id)\
             .order_by(SensorReading.recorded_at.desc())\
             .first()

def get_historical_readings(db: Session, station_id: str, limit: int = 12):
    """Retrieves rolling history buffer of sensor measurements."""
    return db.query(SensorReading)\
             .filter(SensorReading.station_id == station_id)\
             .order_by(SensorReading.recorded_at.desc())\
             .limit(limit)\
             .all()

def create_alert_record(db: Session, station_id: str, severity: str, desc: str, prob: float = 0.0) -> AlertRecord:
    """Records an automated hazard alert in database."""
    alert = AlertRecord(
        station_id=station_id,
        severity=severity,
        description=desc,
        probability=prob,
        acknowledged=False,
        created_at=utcnow()
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)
    return alert

def get_active_alerts(db: Session):
    """Retrieves alerts that are neither acknowledged nor over."""
    return db.query(AlertRecord)\
             .filter(AlertRecord.acknowledged.is_(False), AlertRecord.resolved_at.is_(None))\
             .order_by(AlertRecord.created_at.desc())\
             .all()
