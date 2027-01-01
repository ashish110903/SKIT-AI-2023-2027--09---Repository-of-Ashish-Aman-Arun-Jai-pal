"""
Cloudburst Early Warning & Alarm System - SQLAlchemy Database Models
Author: Ashish Sharma (Backend Lead)
Project ID: SKIT/AI/2023-2027/09
"""

from sqlalchemy import Column, Integer, Float, String, Boolean, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship
from backend.timeutil import utcnow
from backend.database import Base

class Station(Base):
    __tablename__ = "stations"

    id = Column(String(32), primary_key=True, index=True)
    name = Column(String(128), nullable=False)
    # Unknown for stations that register themselves by sending data.
    altitude_m = Column(Float, nullable=True)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    is_active = Column(Boolean, default=True)
    mm_per_tip = Column(Float, nullable=True)  # bench calibration; config.MM_PER_TIP when empty

    readings = relationship("SensorReading", back_populates="station")
    alerts = relationship("AlertRecord", back_populates="station")

class SensorReading(Base):
    __tablename__ = "sensor_readings"
    __table_args__ = (UniqueConstraint("station_id", "recorded_at", name="uq_station_time"),)

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    station_id = Column(String(32), ForeignKey("stations.id"), index=True)
    rainfall_mm = Column(Float, nullable=True)   # rain since the previous packet, sent or worked out
    rainfall_rate = Column(Float, nullable=False)
    rain_accum_1h = Column(Float, default=0.0)
    pressure = Column(Float, nullable=True)
    pressure_drop_rate = Column(Float, nullable=True)
    temperature = Column(Float, nullable=True)
    dew_point = Column(Float, nullable=True)
    humidity = Column(Float, nullable=True)
    battery_pct = Column(Integer, nullable=True)
    signal_rssi = Column(Integer, nullable=True)
    recorded_at = Column(DateTime, default=utcnow, index=True)

    station = relationship("Station", back_populates="readings")

class AlertRecord(Base):
    __tablename__ = "alert_records"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    station_id = Column(String(32), ForeignKey("stations.id"), index=True)
    severity = Column(String(32), nullable=False) # WATCH, WARNING, CRITICAL
    description = Column(String(512), nullable=False)
    probability = Column(Float, default=0.0)
    acknowledged = Column(Boolean, default=False)
    acknowledged_at = Column(DateTime, nullable=True)
    resolved_at = Column(DateTime, nullable=True)  # conditions returned to normal
    created_at = Column(DateTime, default=utcnow, index=True)

    station = relationship("Station", back_populates="alerts")


class DeviceStatus(Base):
    """Last health report received from each node over LoRa."""

    __tablename__ = "device_status"

    station_id = Column(String(32), ForeignKey("stations.id"), primary_key=True)
    last_seen = Column(DateTime, nullable=False)
    sequence = Column(Integer, nullable=False)
    uptime_s = Column(Integer, nullable=False)
    tips_total = Column(Integer, nullable=False)
    battery_mv = Column(Integer, nullable=True)
    flags = Column(Integer, default=0)
    rssi = Column(Integer, nullable=True)
    snr = Column(Float, nullable=True)
    lost_packets = Column(Integer, default=0)
