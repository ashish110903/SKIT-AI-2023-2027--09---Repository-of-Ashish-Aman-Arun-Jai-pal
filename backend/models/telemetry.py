from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, Float, Integer, String

from backend.database import Base


class TelemetryRecord(Base):
    """ORM model for persisted station telemetry readings."""

    __tablename__ = "telemetry_records"

    id = Column(Integer, primary_key=True, index=True)
    station_id = Column(String(100), index=True, nullable=False)
    rainfall_mm = Column(Float, nullable=False)
    pressure_hpa = Column(Float, nullable=False)
    temperature_c = Column(Float, nullable=False)
    humidity_pct = Column(Float, nullable=False)
    timestamp = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
