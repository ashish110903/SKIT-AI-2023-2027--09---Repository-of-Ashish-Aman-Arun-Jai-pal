"""Single path for storing a reading, deriving trends and raising alerts."""

import math
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend import crud
from backend.config import settings
from backend.models import AlertRecord, DeviceStatus, SensorReading
from backend.services.alert_service import alert_service
from backend.services.lora_frames import NodeFrame
from backend.timeutil import to_naive_utc, utcnow

MIN_TREND_HOURS = 0.25  # shorter spans would turn sensor noise into a large hourly rate


class DuplicateReading(ValueError):
    """This station already has a reading for that time."""


class FutureReading(ValueError):
    """The reading time is too far ahead of the server clock."""


def freshness(recorded_at: datetime, now: Optional[datetime] = None) -> str:
    age = ((now or utcnow()) - recorded_at).total_seconds()
    if age <= settings.STALE_AFTER_SECONDS:
        return "live"
    return "stale" if age <= settings.OFFLINE_AFTER_SECONDS else "offline"


def dew_point_c(temperature: Optional[float], humidity: Optional[float]) -> Optional[float]:
    """Magnus approximation."""
    if temperature is None or not humidity:
        return None
    gamma = math.log(humidity / 100.0) + 17.62 * temperature / (243.12 + temperature)
    return round(243.12 * gamma / (17.62 - gamma), 1)


def rain_in_window(readings: list, now: datetime, minutes: int) -> float:
    """Rain (mm) in the last `minutes`.

    A packet sent after a gap carries the rain of the whole gap, so only the share
    that fits the window is counted.
    """
    total, previous = 0.0, None
    window = timedelta(minutes=minutes)
    for item in readings:
        if item.rainfall_mm and item.recorded_at > now - window:
            span = (item.recorded_at - previous).total_seconds() if previous else 0
            total += item.rainfall_mm * min(1.0, window.total_seconds() / span if span > 0 else 1.0)
        previous = item.recorded_at
    return total


def store_reading(
    db: Session,
    station_id: str,
    *,
    recorded_at: Optional[datetime] = None,
    rainfall_mm: Optional[float] = None,
    rainfall_rate: Optional[float] = None,
    rain_accum_1h: Optional[float] = None,
    pressure: Optional[float] = None,
    pressure_drop_rate: Optional[float] = None,
    temperature: Optional[float] = None,
    dew_point: Optional[float] = None,
    humidity: Optional[float] = None,
    battery_pct: Optional[int] = None,
    signal_rssi: Optional[int] = None,
) -> tuple[SensorReading, Optional[dict]]:
    now = utcnow()
    at = to_naive_utc(recorded_at) if recorded_at else now
    if at > now + timedelta(seconds=settings.MAX_FUTURE_SKEW_SECONDS):
        raise FutureReading("Telemetry timestamp cannot be more than 5 minutes in the future.")

    crud.ensure_station(db, station_id)
    reading = SensorReading(
        station_id=station_id, recorded_at=at, rainfall_mm=rainfall_mm, rainfall_rate=rainfall_rate or 0.0,
        pressure=pressure, temperature=temperature, humidity=humidity,
        dew_point=dew_point if dew_point is not None else dew_point_c(temperature, humidity),
        battery_pct=battery_pct, signal_rssi=signal_rssi,
    )
    # Two hours back, so the packet before the window is available for gap handling.
    history = crud.get_readings_since(db, station_id, at - timedelta(hours=2), at)
    if rainfall_mm is None and rainfall_rate is not None and history:
        # The station sent a rate. Long gaps are limited to 10 minutes of that rate.
        minutes = min((at - history[-1].recorded_at).total_seconds() / 60, 10)
        reading.rainfall_mm = round(rainfall_rate * minutes / 60, 4)
    series = history + [reading]
    if rainfall_rate is None:
        window = settings.RAIN_WINDOW_MINUTES
        reading.rainfall_rate = round(rain_in_window(series, at, window) * 60 / window, 2)
    reading.rain_accum_1h = rain_accum_1h if rain_accum_1h is not None else round(rain_in_window(series, at, 60), 2)

    if pressure_drop_rate is None and pressure is not None:
        start = at - timedelta(minutes=settings.TREND_WINDOW_MINUTES)
        earlier = [r for r in history if r.pressure is not None and r.recorded_at >= start]
        if earlier:
            hours = max((at - earlier[0].recorded_at).total_seconds() / 3600, MIN_TREND_HOURS)
            pressure_drop_rate = round((pressure - earlier[0].pressure) / hours, 2)
    reading.pressure_drop_rate = pressure_drop_rate

    db.add(reading)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise DuplicateReading(f"Duplicate telemetry for station '{station_id}' at {at.isoformat()}.") from error
    db.refresh(reading)

    alert = None
    if (now - at).total_seconds() <= settings.ALERT_MAX_READING_AGE_SECONDS:
        alert = alert_service.evaluate_reading(
            db, station_id, reading.rainfall_rate, reading.pressure_drop_rate or 0.0, reading.humidity
        )
    return reading, alert


def store_frame(db: Session, frame: NodeFrame, rssi: Optional[int], snr: Optional[float]) -> dict:
    """Store a LoRa frame. Returns whether it was a repeat and whether to sound the alarm."""
    now = utcnow()
    station = crud.ensure_station(db, frame.station_id)
    status = db.get(DeviceStatus, frame.station_id)
    duplicate = bool(status and status.sequence == frame.sequence and frame.uptime_s <= status.uptime_s + 120
                     and frame.uptime_s >= status.uptime_s)
    reading = None
    if not duplicate:
        tips, lost = 0, 0
        if status:
            rebooted = frame.uptime_s < status.uptime_s or frame.tips_total < status.tips_total
            tips = frame.tips_total if rebooted else frame.tips_total - status.tips_total
            lost = 0 if rebooted else max((frame.sequence - status.sequence) % 65536 - 1, 0)
        else:
            status = DeviceStatus(station_id=frame.station_id, lost_packets=0)
            db.add(status)
        status.lost_packets = (status.lost_packets or 0) + lost
        status.sequence, status.uptime_s, status.tips_total = frame.sequence, frame.uptime_s, frame.tips_total
        status.battery_mv, status.flags = frame.battery_mv, frame.flags
        status.last_seen, status.rssi, status.snr = now, rssi, snr
        reading, _ = store_reading(
            db, frame.station_id, recorded_at=now, rainfall_mm=round(tips * (station.mm_per_tip or settings.MM_PER_TIP), 4),
            pressure=frame.pressure_hpa, temperature=frame.temperature_c, humidity=frame.humidity_pct,
            battery_pct=battery_percent(frame.battery_mv), signal_rssi=rssi,
        )
    alarm = db.query(AlertRecord).filter(
        AlertRecord.station_id == frame.station_id, AlertRecord.severity == "WARNING",
        AlertRecord.acknowledged.is_(False), AlertRecord.resolved_at.is_(None),
    ).first() is not None
    return {"duplicate": duplicate, "reading": reading, "alarm": alarm}


def battery_percent(millivolts: Optional[int]) -> Optional[int]:
    """Rough straight-line estimate for one Li-ion cell (3.3 V empty, 4.2 V full)."""
    return None if millivolts is None else max(0, min(100, round((millivolts - 3300) / 9)))
