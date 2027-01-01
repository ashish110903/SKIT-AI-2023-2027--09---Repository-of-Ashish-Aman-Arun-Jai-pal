"""
Cloudburst Early Warning & Alarm System - AI/ML Prediction Router
Author: Ashish Sharma (Backend Lead)
Project ID: SKIT/AI/2023-2027/09
"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend import crud
from backend.database import get_db
from backend.services.ml_client import ml_client, readings_for_ml
from backend.services.ml_service import ml_service
from backend.services.reading_service import freshness
from backend.timeutil import iso_utc

router = APIRouter(prefix="/predict", tags=["AI/ML Prediction"])

TIERS = ["NORMAL", "WATCH", "WARNING"]
ML_TO_TIER = {"LOW": "NORMAL", "MODERATE": "WATCH", "HIGH": "WATCH", "CRITICAL": "WARNING"}


@router.get("/status", response_model=dict)
def get_prediction_status(
    station_id: str = Query("STN-01", description="Station Identifier"),
    db: Session = Depends(get_db),
):
    """Risk for the dashboard gauge: the higher of the heuristic index and the ml/ assessment.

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
    # Without usable pressure data the ml/ result says nothing about the weather.
    ml_tier = ML_TO_TIER.get(assessment["risk_level"], "NORMAL") if assessment.get("valid_readings", len(readings)) else "NORMAL"
    return {
        **index,
        "station_id": station_id,
        "risk_level": max(index["risk_level"], ml_tier, key=TIERS.index),
        "score_type": "heuristic index, not a calibrated probability",
        "ml_assessment": assessment,
        "data_state": state,
        "as_of": iso_utc(latest.recorded_at),
    }
