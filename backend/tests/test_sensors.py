
import pytest
from pydantic import ValidationError
from fastapi.testclient import TestClient

from backend.main import app
from backend.schemas import SensorTelemetrySchema

client = TestClient(app)


def valid_payload():
    return {
        "station_id": "STATION-001",
        "rainfall_mm": 25.5,
        "pressure_hpa": 850.0,
        "temperature_c": 24.0,
        "humidity_pct": 85.0
    }


def test_root():
    res = client.get("/")
    assert res.status_code == 200


def test_valid_sensor_data():
    data = SensorTelemetrySchema(**valid_payload())
    assert data.station_id == "STATION-001"
    assert data.rainfall_mm == 25.5


def test_default_timestamp():
    data = SensorTelemetrySchema(**valid_payload())
    assert data.timestamp.tzinfo is not None


@pytest.mark.parametrize("field,value", [
    ("station_id", ""),
    ("station_id", "   "),
    ("rainfall_mm", -10.0),
    ("pressure_hpa", 250.0),
    ("pressure_hpa", 1200.0),
    ("temperature_c", -50.0),
    ("temperature_c", 90.0),
    ("humidity_pct", -5.0),
    ("humidity_pct", 110.0),
    ("rainfall_mm", float("nan")),
    ("rainfall_mm", float("inf")),
    ("temperature_c", float("inf")),
])
def test_invalid_sensor_data(field, value):
    payload = valid_payload()
    payload[field] = value

    with pytest.raises(ValidationError):
        SensorTelemetrySchema(**payload)


@pytest.mark.parametrize("field", [
    "station_id",
    "rainfall_mm",
    "pressure_hpa",
    "temperature_c",
    "humidity_pct",
])
def test_missing_sensor_fields(field):
    payload = valid_payload()
    del payload[field]

    with pytest.raises(ValidationError):
        SensorTelemetrySchema(**payload)


def test_high_altitude_pressure():
    payload = valid_payload()
    payload["pressure_hpa"] = 650.0

    data = SensorTelemetrySchema(**payload)
    assert data.pressure_hpa == 650.0
