"""
Cloudburst Early Warning & Alarm System - Configuration
Author: Ashish Sharma (Backend Lead)
Project ID: SKIT/AI/2023-2027/09
"""

import os
from typing import Optional
from pydantic import BaseModel

class Settings(BaseModel):
    PROJECT_NAME: str = "Cloudburst Early Warning & Alarm System"
    API_V1_STR: str = "/api/v1"
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./cloudburst.db")
    
    # Mountain Meteorological Hazard Thresholds
    RAIN_RATE_WATCH_THRESHOLD: float = 20.0       # mm/hr
    RAIN_RATE_WARNING_THRESHOLD: float = 50.0     # mm/hr
    RAIN_RATE_EXTREME_THRESHOLD: float = 100.0    # mm/hr, warns without a pressure drop
    PRESSURE_DROP_WATCH_THRESHOLD: float = -2.0   # hPa/hr
    PRESSURE_DROP_WARNING_THRESHOLD: float = -3.5 # hPa/hr
    HUMIDITY_SATURATION_THRESHOLD: float = 90.0   # %
    
    # Telemetry handling
    RAIN_WINDOW_MINUTES: int = 15
    TREND_WINDOW_MINUTES: int = 60
    STALE_AFTER_SECONDS: int = 90
    OFFLINE_AFTER_SECONDS: int = 300
    MAX_FUTURE_SKEW_SECONDS: int = 300
    ALERT_MAX_READING_AGE_SECONDS: int = 900
    ALERT_REPEAT_MINUTES: int = 15
    ALERT_CLEAR_MINUTES: int = 30  # quiet time before an alert ends by itself
    MM_PER_TIP: float = 0.2794
    INGEST_MAX_PER_MINUTE: int = 600
    # When set, ingestion requests must send this value in the X-API-Key header.
    INGEST_API_KEY: Optional[str] = os.getenv("INGEST_API_KEY") or None

    # Pre-configured Mountain Sensor Nodes
    MONITORED_STATIONS: dict = {
        "STN-01": {"name": "Mussoorie Ridge", "altitude_m": 2005, "lat": 30.4598, "lon": 78.0644},
        "STN-02": {"name": "Kedarnath Valley", "altitude_m": 3583, "lat": 30.7346, "lon": 79.0669},
        "STN-03": {"name": "Shimla Peak", "altitude_m": 2276, "lat": 31.1048, "lon": 77.1734},
        "STN-04": {"name": "Nainital Slopes", "altitude_m": 2084, "lat": 29.3919, "lon": 79.4542}
    }

settings = Settings()


class Config:
    """Names used by app_factory.py."""

    PROJECT_NAME = settings.PROJECT_NAME
    VERSION = "1.0.0"
    DATABASE_URL = settings.DATABASE_URL
    LORA_PORT = os.getenv("LORA_PORT", "/dev/ttyUSB0")


config = Config()
