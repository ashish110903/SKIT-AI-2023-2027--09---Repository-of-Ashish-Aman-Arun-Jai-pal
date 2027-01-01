from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from backend.main import app, root
from backend.routes.health import get_health
from backend.routes.sensors import (
    get_latest_telemetry,
    get_station_latest_telemetry,
    ingest_telemetry,
    reset_telemetry_store,
)
from backend.schemas import SensorTelemetrySchema


@pytest.fixture(autouse=True)
def clean_store():
    reset_telemetry_store()
    yield
    reset_telemetry_store()


def make_payload(**overrides):
    base = {
        "station_id": "STN-ALM-01",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "rainfall_mm": 12.5,
        "pressure_hpa": 985.0,
        "temperature_c": 19.5,
        "humidity_pct": 84.0,
    }
    base.update(overrides)
    return base


def test_app_routes_and_health():
    paths = {getattr(route, "path", None) for route in app.routes}
    assert "/" in paths
    assert root()["status"] == "online"
    assert get_health().status == "healthy"


def test_ingest_and_latest_station_retrieval():
    schema = SensorTelemetrySchema(**make_payload())
    body = ingest_telemetry(schema)
    assert body["status"] == "accepted"
    assert body["station_id"] == "STN-ALM-01"
    assert body["freshness_state"] == "live"

    all_res = get_latest_telemetry(station_id=None)
    assert all_res["count"] == 1

    one_res = get_station_latest_telemetry("STN-ALM-01")
    assert one_res["rainfall_mm"] == 12.5
    assert one_res["freshness_state"] == "live"


def test_duplicate_telemetry_rejected():
    schema = SensorTelemetrySchema(**make_payload())
    first = ingest_telemetry(schema)
    assert first["status"] == "accepted"

    with pytest.raises(HTTPException) as exc:
        ingest_telemetry(schema)
    assert exc.value.status_code == 409


def test_future_timestamp_rejected():
    future_ts = (datetime.now(timezone.utc) + timedelta(minutes=15)).isoformat()
    schema = SensorTelemetrySchema(**make_payload(timestamp=future_ts))
    with pytest.raises(HTTPException) as exc:
        ingest_telemetry(schema)
    assert exc.value.status_code == 422


def test_stale_and_offline_freshness_classification():
    stale_ts = (datetime.now(timezone.utc) - timedelta(seconds=120)).isoformat()
    res_stale = ingest_telemetry(
        SensorTelemetrySchema(**make_payload(station_id="STN-STALE", timestamp=stale_ts))
    )
    assert res_stale["freshness_state"] == "stale"

    offline_ts = (datetime.now(timezone.utc) - timedelta(minutes=15)).isoformat()
    res_off = ingest_telemetry(
        SensorTelemetrySchema(**make_payload(station_id="STN-OFF", timestamp=offline_ts))
    )
    assert res_off["freshness_state"] == "offline"


def test_missing_and_invalid_readings_rejected_by_schema():
    with pytest.raises(ValidationError):
        SensorTelemetrySchema(station_id="STN-01")

    with pytest.raises(ValidationError):
        SensorTelemetrySchema(**make_payload(rainfall_mm=-3.0))


def test_unknown_station_returns_404():
    with pytest.raises(HTTPException) as exc:
        get_station_latest_telemetry("UNKNOWN-99")
    assert exc.value.status_code == 404
