"""
Cloudburst Early Warning & Alarm System - AI/ML Prediction Router
Author: Ashish Sharma (Backend Lead)
Project ID: SKIT/AI/2023-2027/09
"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend import crud
from backend.database import get_db
from backend.services.alert_service import alert_service
from backend.services.ml_client import ml_client, readings_for_ml
from backend.services.ml_service import ml_service
from backend.services.reading_service import freshness
from backend.timeutil import iso_utc

router = APIRouter(prefix="/predict", tags=["AI/ML Prediction"])



@router.get("/status", response_model=dict)
def get_prediction_status(
    station_id: str = Query("STN-01", description="Station Identifier"),
    db: Session = Depends(get_db),
):
    """Risk for the dashboard gauge.

    WARNING comes only from the alert rules, so the gauge and the alarm always agree. The
    heuristic index and the ml/ assessment can raise the level to WATCH.

    With no recent reading the level is UNKNOWN. It is never reported as normal.
    """
    latest = crud.get_latest_reading(db, station_id)
    state = freshness(latest.recorded_at) if latest else "unavailable"
    if state in ("offline", "unavailable"):
        return {
            "station_id": station_id, "probability": None, "risk_level": "UNKNOWN", "factors": {},
            "data_state": state, "as_of": iso_utc(latest.recorded_at) if latest else None,
        }
    index = ml_service.predict_risk(
        latest.rainfall_rate, latest.pressure_drop_rate or 0.0, latest.temperature or 0.0, latest.humidity or 0.0
    )
    readings = readings_for_ml(db, station_id, latest.recorded_at)
    assessment = ml_client.assess(readings)
    level = alert_service.classify(latest.rainfall_rate, latest.pressure_drop_rate or 0.0) or "NORMAL"
    if level == "NORMAL" and (index["risk_level"] != "NORMAL" or assessment["risk_level"] != "LOW"):
        level = "WATCH"
    return {
        **index,
        "station_id": station_id,
        "risk_level": level,
        "score_type": "heuristic index, not a calibrated probability",
        "ml_assessment": assessment,
        "data_state": state,
        "as_of": iso_utc(latest.recorded_at),
    }
