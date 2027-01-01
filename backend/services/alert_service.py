"""
Cloudburst Early Warning & Alarm System - Hazard Detection & Alert Service
Author: Ashish Sharma (Backend Lead)
Project ID: SKIT/AI/2023-2027/09
"""

from datetime import timedelta
from typing import Dict, Optional

from sqlalchemy.orm import Session

from backend import crud
from backend.config import settings
from backend.models import AlertRecord
from backend.services.ml_service import ml_service
from backend.timeutil import utcnow

SEVERITY_ORDER = {"WATCH": 1, "WARNING": 2}


class AlertService:
    @staticmethod
    def classify(rain_rate: float, pressure_drop: float) -> Optional[str]:
        """Return WARNING, WATCH or None for the rule thresholds in config.py."""
        if rain_rate >= settings.RAIN_RATE_EXTREME_THRESHOLD:
            return "WARNING"
        if (rain_rate >= settings.RAIN_RATE_WARNING_THRESHOLD
                and pressure_drop <= settings.PRESSURE_DROP_WARNING_THRESHOLD):
            return "WARNING"
        if (rain_rate >= settings.RAIN_RATE_WATCH_THRESHOLD
                or pressure_drop <= settings.PRESSURE_DROP_WATCH_THRESHOLD):
            return "WATCH"
        return None

    def evaluate_reading(
        self, db: Session, station_id: str, rain_rate: float, pressure_drop: float, humidity: Optional[float]
    ) -> Optional[Dict]:
        """Record an alert when thresholds are crossed.

        A continuing event does not create a new alert for every reading: the same or a
        lower severity is held back for ALERT_REPEAT_MINUTES. A higher severity is always sent.
        """
        level = self.classify(rain_rate, pressure_drop)
        if level is None:
            self.clear_finished(db, station_id)
            return None
        recent = db.query(AlertRecord).filter(
            AlertRecord.station_id == station_id,
            AlertRecord.created_at >= utcnow() - timedelta(minutes=settings.ALERT_REPEAT_MINUTES),
        ).all()
        if any(SEVERITY_ORDER.get(a.severity, 0) >= SEVERITY_ORDER[level] for a in recent):
            return None

        title = "WARNING: Possible cloudburst conditions" if level == "WARNING" else "WATCH: Conditions building"
        desc = f"{title} at {station_id}. Rain rate {rain_rate:.1f} mm/h, pressure change {pressure_drop:.1f} hPa/h."
        score = ml_service.predict_risk(rain_rate, pressure_drop, 0.0, humidity or 0.0)["probability"]
        alert = crud.create_alert_record(db, station_id, level, desc, prob=score)
        return {"id": alert.id, "stationId": station_id, "level": level, "desc": desc, "probability": score}


    def clear_finished(self, db: Session, station_id: str) -> int:
        """End alerts after ALERT_CLEAR_MINUTES of normal readings.

        Silence is not treated as normal: readings must cover the whole quiet period.
        """
        now = utcnow()
        start = now - timedelta(minutes=settings.ALERT_CLEAR_MINUTES)
        active = db.query(AlertRecord).filter(
            AlertRecord.station_id == station_id, AlertRecord.resolved_at.is_(None), AlertRecord.created_at <= start,
        ).all()
        if not active:
            return 0
        readings = crud.get_readings_since(db, station_id, start - timedelta(seconds=settings.OFFLINE_AFTER_SECONDS), now)
        times = [r.recorded_at for r in readings]
        longest_gap = max((b - a for a, b in zip(times, times[1:] + [now])), default=now - start)
        if not times or times[0] > start or longest_gap.total_seconds() > settings.OFFLINE_AFTER_SECONDS:
            return 0
        if any(self.classify(r.rainfall_rate, r.pressure_drop_rate or 0.0) for r in readings if r.recorded_at >= start):
            return 0
        for alert in active:
            alert.resolved_at = now
        db.commit()
        return len(active)


alert_service = AlertService()
