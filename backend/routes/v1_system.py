"""Stations, device health and statistics, all read from the database."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend import crud
from backend.config import settings
from backend.database import get_db
from backend.models import AlertRecord, DeviceStatus, SensorReading, Station
from backend.services.lora_frames import (
    FLAG_ALARM_ACTIVE, FLAG_BME_FAIL, FLAG_BME_STUCK, FLAG_CALIBRATING, FLAG_LORA_RECOVERED, FLAG_LOW_BATTERY,
    FLAG_RESET_AFTER_HANG,
)
from backend.routes.security import require_ingest_key
from backend.services.reading_service import freshness
from backend.timeutil import iso_utc

router = APIRouter(tags=["System"])

FLAG_NAMES = {
    FLAG_BME_FAIL: "BME280 not responding",
    FLAG_LORA_RECOVERED: "LoRa link recovered after failures",
    FLAG_LOW_BATTERY: "Low battery",
    FLAG_ALARM_ACTIVE: "Local alarm sounding",
    FLAG_BME_STUCK: "BME280 readings are not changing",
    FLAG_CALIBRATING: "Rain gauge calibration running; rain is not counted",
    FLAG_RESET_AFTER_HANG: "Node restarted after a program fault",
}


@router.get("/stations")
def list_stations(db: Session = Depends(get_db)):
    """Configured and self-registered stations with their real health."""
    known = {s.id: s for s in db.query(Station)}
    result = []
    for station_id in sorted(set(known) | set(settings.MONITORED_STATIONS)):
        preset, row = settings.MONITORED_STATIONS.get(station_id, {}), known.get(station_id)
        latest = crud.get_latest_reading(db, station_id) if row else None
        device = db.get(DeviceStatus, station_id) if row else None
        result.append({
            "id": station_id,
            "name": row.name if row else preset["name"],
            "altitude_m": row.altitude_m if row else preset["altitude_m"],
            "latitude": row.latitude if row else preset["lat"],
            "longitude": row.longitude if row else preset["lon"],
            "mm_per_tip": (row.mm_per_tip if row else None) or settings.MM_PER_TIP,
            "calibrated": bool(row and row.mm_per_tip),
            "state": freshness(latest.recorded_at) if latest else "unavailable",
            "last_seen": iso_utc(latest.recorded_at) if latest else None,
            "device": None if device is None else {
                "battery_mv": device.battery_mv, "rssi": device.rssi, "snr": device.snr,
                "uptime_s": device.uptime_s, "lost_packets": device.lost_packets,
                "issues": [name for bit, name in FLAG_NAMES.items() if (device.flags or 0) & bit],
            },
        })
    return result


class RainGaugeCalibration(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    # Real gauges measure about 0.1 to 0.5 mm per tip. Wider values point to a typing mistake.
    mm_per_tip: float = Field(..., ge=0.05, le=2.0)


@router.put("/stations/{station_id}/calibration", dependencies=[Depends(require_ingest_key)])
def set_calibration(station_id: str, body: RainGaugeCalibration, db: Session = Depends(get_db)):
    """Save the bench-tested mm per tip. It applies to packets received from now on."""
    if db.get(Station, station_id) is None and station_id not in settings.MONITORED_STATIONS:
        raise HTTPException(status_code=404, detail=f"Station '{station_id}' is not known.")
    station = crud.ensure_station(db, station_id)
    station.mm_per_tip = body.mm_per_tip
    db.commit()
    return {"station_id": station_id, "mm_per_tip": station.mm_per_tip}


@router.get("/stats")
def get_stats(db: Session = Depends(get_db)):
    last_seen = db.query(func.max(SensorReading.recorded_at)).group_by(SensorReading.station_id).all()
    return {
        "readings_stored": db.query(SensorReading).count(),
        "live_stations": sum(freshness(row[0]) == "live" for row in last_seen),
        "alerts_raised": db.query(AlertRecord).count(),
        "alerts_active": len(crud.get_active_alerts(db)),
    }
