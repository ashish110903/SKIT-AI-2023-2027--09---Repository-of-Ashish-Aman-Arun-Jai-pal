"""Stations, device health and statistics, all read from the database."""

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend import crud
from backend.config import settings
from backend.database import get_db
from backend.models import AlertRecord, DeviceStatus, SensorReading, Station
from backend.services.lora_frames import (
    FLAG_ALARM_ACTIVE, FLAG_BME_FAIL, FLAG_LORA_RECOVERED, FLAG_LOW_BATTERY,
)
from backend.services.reading_service import freshness
from backend.timeutil import iso_utc

router = APIRouter(tags=["System"])

FLAG_NAMES = {
    FLAG_BME_FAIL: "BME280 not responding",
    FLAG_LORA_RECOVERED: "LoRa link recovered after failures",
    FLAG_LOW_BATTERY: "Low battery",
    FLAG_ALARM_ACTIVE: "Local alarm sounding",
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
            "state": freshness(latest.recorded_at) if latest else "unavailable",
            "last_seen": iso_utc(latest.recorded_at) if latest else None,
            "device": None if device is None else {
                "battery_mv": device.battery_mv, "rssi": device.rssi, "snr": device.snr,
                "uptime_s": device.uptime_s, "lost_packets": device.lost_packets,
                "issues": [name for bit, name in FLAG_NAMES.items() if (device.flags or 0) & bit],
            },
        })
    return result


@router.get("/stats")
def get_stats(db: Session = Depends(get_db)):
    last_seen = db.query(func.max(SensorReading.recorded_at)).group_by(SensorReading.station_id).all()
    return {
        "readings_stored": db.query(SensorReading).count(),
        "live_stations": sum(freshness(row[0]) == "live" for row in last_seen),
        "alerts_raised": db.query(AlertRecord).count(),
        "alerts_active": db.query(AlertRecord).filter(AlertRecord.acknowledged.is_(False)).count(),
    }
