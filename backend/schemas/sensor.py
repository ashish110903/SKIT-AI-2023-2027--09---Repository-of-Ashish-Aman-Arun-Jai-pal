"""
Cloudburst Early Warning & Alarm System - Pydantic Validation Schemas
Author: Ashish Sharma (Backend Lead)
Project ID: SKIT/AI/2023-2027/09
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class SensorTelemetryCreate(BaseModel):
    """One reading. NaN and infinity are rejected for every number."""

    model_config = ConfigDict(allow_inf_nan=False)

    station_id: str = Field(..., min_length=1, max_length=32, pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
    rainfall_rate: float = Field(..., ge=0.0, le=1000.0, description="Rainfall intensity in mm/hr")
    rain_accum_1h: Optional[float] = Field(None, ge=0.0, description="1-hour accumulated rain in mm")
    # 300 hPa lower limit: Kedarnath (3,583 m) is normally near 650 hPa.
    pressure: float = Field(..., ge=300.0, le=1100.0, description="Station pressure in hPa")
    pressure_drop_rate: Optional[float] = Field(None, description="Pressure change in hPa/hr; derived when omitted")
    temperature: float = Field(..., ge=-40.0, le=85.0, description="Ambient temperature in C")
    dew_point: Optional[float] = Field(None, description="Dew point in C; derived when omitted")
    humidity: float = Field(..., ge=0.0, le=100.0, description="Relative humidity in %")
    battery_pct: Optional[int] = Field(None, ge=0, le=100)
    signal_rssi: Optional[int] = Field(None, ge=-200, le=0)
    timestamp: Optional[datetime] = Field(None, description="Measurement time; server time when omitted")


class LoRaUplink(BaseModel):
    """Raw frame forwarded by the LoRa gateway."""

    model_config = ConfigDict(allow_inf_nan=False)

    frame: str = Field(..., min_length=8, max_length=160)
    rssi: Optional[int] = Field(None, ge=-200, le=0)
    snr: Optional[float] = Field(None, ge=-30, le=30)
