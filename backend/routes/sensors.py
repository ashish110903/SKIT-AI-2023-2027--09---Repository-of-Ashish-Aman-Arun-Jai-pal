from datetime import datetime, timedelta, timezone
import logging
from typing import Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.database import SessionLocal
from backend.routes.security import require_ingest_key
from backend.schemas import SensorTelemetrySchema
from backend.services.reading_service import DuplicateReading, store_reading

logger = logging.getLogger("cloudburst.telemetry")

router = APIRouter(prefix="/api/telemetry", tags=["Sensors"])

STALE_AFTER_SECONDS = 90
OFFLINE_AFTER_SECONDS = 300
MAX_FUTURE_SKEW_SECONDS = 300

# In-memory station telemetry cache keyed by station_id for fast latest retrieval
_LATEST_BY_STATION: Dict[str, dict] = {}


def _normalize_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def compute_freshness_state(recorded_at: datetime, now: Optional[datetime] = None) -> str:
    """Classify telemetry freshness into live, stale, or offline."""
    ref = _normalize_utc(now or datetime.now(timezone.utc))
    age_sec = (ref - _normalize_utc(recorded_at)).total_seconds()
    if age_sec <= STALE_AFTER_SECONDS:
        return "live"
    if age_sec <= OFFLINE_AFTER_SECONDS:
        return "stale"
    return "offline"


def reset_telemetry_store():
    """Clear in-memory telemetry cache (primarily for deterministic testing)."""
    _LATEST_BY_STATION.clear()


@router.post("/ingest", dependencies=[Depends(require_ingest_key)])
def ingest_telemetry(data: SensorTelemetrySchema):
    """Ingest and validate station telemetry with duplicate and timestamp checks."""
    now = datetime.now(timezone.utc)
    ts = _normalize_utc(data.timestamp)

    if ts > now + timedelta(seconds=MAX_FUTURE_SKEW_SECONDS):
        logger.warning(
            "Rejected future-dated telemetry",
            extra={"station_id": data.station_id, "timestamp": ts.isoformat()},
        )
        raise HTTPException(
            status_code=422,
            detail="Telemetry timestamp cannot be more than 5 minutes in the future.",
        )

    try:
        with SessionLocal() as db:
            store_reading(
                db, data.station_id, recorded_at=ts, rainfall_mm=data.rainfall_mm,
                pressure=data.pressure_hpa, temperature=data.temperature_c, humidity=data.humidity_pct,
            )
    except DuplicateReading as error:
        raise HTTPException(status_code=409, detail=str(error))

    freshness = compute_freshness_state(ts, now)
    entry = {
        "station_id": data.station_id,
        "timestamp": ts.isoformat(),
        "rainfall_mm": data.rainfall_mm,
        "pressure_hpa": data.pressure_hpa,
        "temperature_c": data.temperature_c,
        "humidity_pct": data.humidity_pct,
        "freshness_state": freshness,
        "ingested_at": now.isoformat(),
    }

    prev = _LATEST_BY_STATION.get(data.station_id)
    if prev is None or ts >= datetime.fromisoformat(prev["timestamp"]):
        _LATEST_BY_STATION[data.station_id] = entry

    logger.info(
        "Accepted telemetry",
        extra={"station_id": data.station_id, "freshness_state": freshness},
    )
    return {
        "status": "accepted",
        "station_id": data.station_id,
        "freshness_state": freshness,
        "recorded_at": ts.isoformat(),
    }


@router.get("/latest")
def get_latest_telemetry(station_id: Optional[str] = Query(default=None)):
    """Retrieve latest telemetry for all stations or a specific station_id."""
    now = datetime.now(timezone.utc)
    if station_id is not None:
        item = _LATEST_BY_STATION.get(station_id)
        if item is None:
            raise HTTPException(
                status_code=404,
                detail=f"No telemetry recorded for station '{station_id}'.",
            )
        updated = dict(item)
        updated["freshness_state"] = compute_freshness_state(
            datetime.fromisoformat(item["timestamp"]), now
        )
        return updated

    stations = []
    for item in _LATEST_BY_STATION.values():
        updated = dict(item)
        updated["freshness_state"] = compute_freshness_state(
            datetime.fromisoformat(item["timestamp"]), now
        )
        stations.append(updated)
    return {"count": len(stations), "stations": stations}


@router.get("/latest/{station_id}")
def get_station_latest_telemetry(station_id: str):
    """Retrieve latest telemetry for a specific station path parameter."""
    return get_latest_telemetry(station_id=station_id)
