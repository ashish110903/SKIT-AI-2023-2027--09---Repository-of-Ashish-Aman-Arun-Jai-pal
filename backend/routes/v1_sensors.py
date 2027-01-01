"""
Cloudburst Early Warning & Alarm System - Sensor Ingestion API Router
Author: Ashish Sharma (Backend Lead)
Project ID: SKIT/AI/2023-2027/09
"""

from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Response
from pydantic import ValidationError
from sqlalchemy.orm import Session

from backend import crud
from backend.crud.aggregation_crud import hourly_summary, start_of_period
from backend.database import get_db
from backend.middleware.rate_limit import limit_ingestion
from backend.models import SensorReading
from backend.routes.security import require_ingest_key
from backend.schemas import LoRaUplink, SensorTelemetryCreate
from backend.services.lora_frames import FrameError, build_ack, parse_frame
from backend.services.reading_service import (
    DuplicateReading, FutureReading, freshness, store_frame, store_reading,
)
from backend.timeutil import iso_utc, to_naive_utc, utcnow
from backend.utils.exporter import export_telemetry_to_csv

router = APIRouter(prefix="/sensors", tags=["Sensors Telemetry"])
INGEST = [Depends(limit_ingestion), Depends(require_ingest_key)]


def _store(db: Session, payload: SensorTelemetryCreate):
    values = payload.model_dump(exclude={"station_id", "timestamp"})
    return store_reading(db, payload.station_id, recorded_at=payload.timestamp, **values)


@router.post("/telemetry", status_code=201, dependencies=INGEST)
def ingest_telemetry(payload: SensorTelemetryCreate, db: Session = Depends(get_db)):
    """Validate and store one reading, then check the alert rules."""
    try:
        record, alert = _store(db, payload)
    except DuplicateReading as error:
        raise HTTPException(status_code=409, detail=str(error))
    except FutureReading as error:
        raise HTTPException(status_code=422, detail=str(error))
    return {
        "status": "success",
        "message": f"Telemetry processed for {payload.station_id}",
        "record_id": record.id,
        "timestamp": iso_utc(record.recorded_at),
        "alert": alert,
    }


@router.post("/telemetry/batch", dependencies=INGEST)
def ingest_batch(packets: List[dict] = Body(..., min_length=1, max_length=500), db: Session = Depends(get_db)):
    """Store buffered readings. One bad packet does not block the others."""
    accepted, rejected = 0, []
    for index, packet in enumerate(packets):
        try:
            _store(db, SensorTelemetryCreate(**packet))
            accepted += 1
        except ValidationError as error:
            fields = sorted({".".join(map(str, e["loc"])) for e in error.errors()})
            rejected.append({"index": index, "reason": "Invalid fields: " + ", ".join(fields)})
        except (DuplicateReading, FutureReading, TypeError) as error:
            rejected.append({"index": index, "reason": str(error)})
    return {"accepted": accepted, "rejected": rejected}


@router.post("/lora", dependencies=INGEST)
def ingest_lora(uplink: LoRaUplink, db: Session = Depends(get_db)):
    """Store a raw LoRa frame and return the acknowledgement to transmit."""
    try:
        frame = parse_frame(uplink.frame)
    except FrameError as error:
        raise HTTPException(status_code=422, detail=f"Invalid LoRa frame: {error}")
    result = store_frame(db, frame, uplink.rssi, uplink.snr)
    return {
        "status": "duplicate" if result["duplicate"] else "stored",
        "ack": build_ack(frame.station_id, frame.sequence, result["alarm"]),
        "alarm": result["alarm"],
    }


@router.get("/latest")
def get_latest_telemetry(station_id: str = Query("STN-01"), db: Session = Depends(get_db)):
    """Latest stored reading. Returns 404 instead of made-up normal values when there is none."""
    r = crud.get_latest_reading(db, station_id)
    if r is None:
        raise HTTPException(status_code=404, detail=f"No telemetry recorded for station '{station_id}'.")
    return {
        "stationId": r.station_id,
        "timestamp": iso_utc(r.recorded_at),
        "freshness": freshness(r.recorded_at),
        "rainfallRate": r.rainfall_rate,
        "rainAccum1h": r.rain_accum_1h,
        "pressure": r.pressure,
        "pressureDropRate": r.pressure_drop_rate,
        "temperature": r.temperature,
        "dewPoint": r.dew_point,
        "humidity": r.humidity,
        "battery": None if r.battery_pct is None else f"{r.battery_pct}%",
        "signal": None if r.signal_rssi is None else f"{r.signal_rssi} dBm",
    }


def _newest(db: Session, station_id: str, start: Optional[datetime], end: Optional[datetime], limit: int):
    query = db.query(SensorReading).filter(SensorReading.station_id == station_id)
    if start:
        query = query.filter(SensorReading.recorded_at >= to_naive_utc(start))
    if end:
        query = query.filter(SensorReading.recorded_at <= to_naive_utc(end))
    return query.order_by(SensorReading.recorded_at.desc()).limit(limit).all()


@router.get("/history")
def get_telemetry_history(
    station_id: str = Query("STN-01"),
    limit: int = Query(12, ge=1, le=1000),
    start: Optional[datetime] = Query(None),
    end: Optional[datetime] = Query(None),
    db: Session = Depends(get_db),
):
    """Stored readings, oldest first, for the dashboard graphs."""
    rows = _newest(db, station_id, start, end, limit)
    return [
        {
            "id": r.id, "station_id": r.station_id, "rainfall_rate": r.rainfall_rate, "pressure": r.pressure,
            "temperature": r.temperature, "humidity": r.humidity, "recorded_at": iso_utc(r.recorded_at),
        }
        for r in reversed(rows)
    ]


@router.get("/summary")
def get_hourly_summary(
    station_id: str = Query("STN-01"), hours: int = Query(24, ge=1, le=168), db: Session = Depends(get_db),
):
    """Rain total, peak rate and pressure range for each hour. Hours without data are left out."""
    rows = hourly_summary(db, station_id, start_of_period(utcnow(), hours))
    return [{**row, "hour": iso_utc(row["hour"])} for row in rows]


@router.get("/export.csv")
def export_readings(
    station_id: str = Query("STN-01", pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$"),
    start: Optional[datetime] = Query(None),
    end: Optional[datetime] = Query(None),
    limit: int = Query(10000, ge=1, le=100000),
    db: Session = Depends(get_db),
):
    """Stored readings as a CSV file that `python -m ml.data.load_csv` can check."""
    rows = _newest(db, station_id, start, end, limit)
    text = export_telemetry_to_csv([
        {
            "timestamp": iso_utc(r.recorded_at), "station_id": r.station_id, "rainfall_mm": r.rainfall_mm,
            "pressure_hpa": r.pressure, "temperature_c": r.temperature, "humidity_pct": r.humidity,
        }
        for r in reversed(rows)
    ])
    return Response(text, media_type="text/csv", headers={
        "Content-Disposition": f'attachment; filename="{station_id}_readings.csv"',
    })
