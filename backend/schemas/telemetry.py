from datetime import datetime, timezone

from pydantic import BaseModel, Field


class SensorTelemetrySchema(BaseModel):
    """
    Validates environmental telemetry received
    from cloudburst monitoring sensor stations.
    """

    station_id: str = Field(
        ...,
        min_length=1,
        max_length=100,
        pattern=r"^\S(?:.*\S)?$",
        description="Unique monitoring station ID",
    )

    timestamp: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="Sensor data collection timestamp",
    )

    rainfall_mm: float = Field(
        ...,
        ge=0.0,
        allow_inf_nan=False,
        description="Recorded rainfall in millimeters",
    )

    pressure_hpa: float = Field(
        ...,
        ge=300.0,
        le=1100.0,
        allow_inf_nan=False,
        description="Atmospheric pressure in hPa",
    )

    temperature_c: float = Field(
        ...,
        ge=-40.0,
        le=85.0,
        allow_inf_nan=False,
        description="Ambient temperature in Celsius",
    )

    humidity_pct: float = Field(
        ...,
        ge=0.0,
        le=100.0,
        allow_inf_nan=False,
        description="Relative humidity percentage",
    )
