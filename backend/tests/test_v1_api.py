"""API integration tests for storage, validation, trends, alerts and LoRa frames."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from backend import crud
from backend.config import settings
from backend.database import Base, SessionLocal, engine
from backend.db_upgrade import upgrade_database
from backend.main import app
from backend.middleware.rate_limit import RateLimiter
from backend.services.lora_frames import FrameError, checksum, parse_frame
from backend.timeutil import iso_utc, utcnow

client = TestClient(app)
V1 = "/api/v1"


@pytest.fixture(autouse=True)
def empty_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)


def packet(minutes_ago=0.0, **changes):
    data = {
        "station_id": "STN-02", "rainfall_rate": 1.0, "pressure": 650.0, "temperature": 9.0,
        "humidity": 80.0, "timestamp": iso_utc(utcnow() - timedelta(minutes=minutes_ago)),
    }
    data.update(changes)
    return data


def frame(seq, tips, uptime, pressure="6500", flags="0", station="STN-02"):
    body = f"CB,1,{station},{seq},{uptime},{tips},{pressure},90,800,3900,{flags}"
    return f"${body}*{checksum(body)}"


@pytest.mark.parametrize("path,body", [
    (f"{V1}/sensors/telemetry", '{"station_id":"STN-02","rainfall_rate":NaN,"pressure":650,"temperature":9,"humidity":80}'),
    (f"{V1}/sensors/telemetry", '{"station_id":"STN-02","rainfall_rate":1,"pressure":Infinity,"temperature":9,"humidity":80}'),
    (f"{V1}/sensors/telemetry", '{"station_id":"STN-02","rainfall_rate":1,"pressure":650,"pressure_drop_rate":NaN,"temperature":9,"humidity":80}'),
    ("/api/telemetry/ingest", '{"station_id":"A","rainfall_mm":NaN,"pressure_hpa":650,"temperature_c":9,"humidity_pct":80}'),
])
def test_nan_and_infinity_return_422(path, body):
    res = client.post(path, content=body, headers={"Content-Type": "application/json"})
    assert res.status_code == 422
    assert res.json()["error_type"] == "validation_error"


def test_no_data_is_reported_as_unknown_not_normal():
    assert client.get(f"{V1}/sensors/latest?station_id=STN-02").status_code == 404
    status = client.get(f"{V1}/predict/status?station_id=STN-02").json()
    assert status["risk_level"] == "UNKNOWN" and status["probability"] is None


def test_offline_station_is_not_reported_as_normal():
    client.post(f"{V1}/sensors/telemetry", json=packet(minutes_ago=30))
    status = client.get(f"{V1}/predict/status?station_id=STN-02").json()
    assert (status["risk_level"], status["data_state"]) == ("UNKNOWN", "offline")


def test_high_altitude_reading_duplicate_and_future_time():
    body = packet()
    assert client.post(f"{V1}/sensors/telemetry", json=body).status_code == 201
    assert client.post(f"{V1}/sensors/telemetry", json=body).status_code == 409
    assert client.post(f"{V1}/sensors/telemetry", json=packet(minutes_ago=-10)).status_code == 422


def test_pressure_trend_is_derived_from_stored_readings():
    client.post(f"{V1}/sensors/telemetry", json=packet(minutes_ago=30, pressure=652.0))
    client.post(f"{V1}/sensors/telemetry", json=packet(pressure=650.0))
    latest = client.get(f"{V1}/sensors/latest?station_id=STN-02").json()
    assert latest["pressureDropRate"] == pytest.approx(-4.0, abs=0.05)
    assert latest["timestamp"].endswith("+00:00")
    assert latest["battery"] is None


def test_alert_is_raised_once_escalates_and_can_be_acknowledged():
    send = lambda ago, rain: client.post(
        f"{V1}/sensors/telemetry", json=packet(minutes_ago=ago, rainfall_rate=rain, pressure_drop_rate=-4.0)
    ).json()["alert"]
    assert send(3, 25.0)["level"] == "WATCH"
    assert send(2, 26.0) is None
    warning = send(1, 70.0)
    assert warning["level"] == "WARNING"
    assert send(0, 75.0) is None
    active = client.get(f"{V1}/alerts/active").json()
    assert [a["level"] for a in active] == ["WARNING", "WATCH"]
    assert client.post(f"{V1}/alerts/{warning['id']}/ack").status_code == 200
    assert [a["level"] for a in client.get(f"{V1}/alerts/active").json()] == ["WATCH"]
    history = client.get(f"{V1}/alerts/history").json()
    assert history[0]["acknowledged"] and history[0]["acknowledgedAt"]
    assert client.post(f"{V1}/alerts/9999/ack").status_code == 404


def test_extreme_rain_warns_without_pressure_drop():
    res = client.post(f"{V1}/sensors/telemetry", json=packet(rainfall_rate=120.0, pressure_drop_rate=0.0))
    assert res.json()["alert"]["level"] == "WARNING"


def test_old_buffered_reading_is_stored_without_an_alert():
    res = client.post(f"{V1}/sensors/telemetry", json=packet(minutes_ago=60, rainfall_rate=150.0))
    assert res.status_code == 201 and res.json()["alert"] is None


def test_batch_keeps_good_packets():
    good = packet(minutes_ago=5)
    res = client.post(f"{V1}/sensors/telemetry/batch", json=[good, packet(humidity=150), good, packet(minutes_ago=4)])
    assert res.json()["accepted"] == 2
    assert [r["index"] for r in res.json()["rejected"]] == [1, 2]
    assert len(client.get(f"{V1}/sensors/history?station_id=STN-02").json()) == 2


def test_lora_frame_storage_ack_and_lost_packet_recovery():
    send = lambda f: client.post(f"{V1}/sensors/lora", json={"frame": f, "rssi": -101, "snr": 6.5})
    first = send(frame(1, 100, 60)).json()
    assert first["status"] == "stored" and first["ack"].startswith("$AK,1,STN-02,1,0*")
    assert send(frame(1, 100, 62)).json()["status"] == "duplicate"
    # Packets 2 and 3 are lost. The running tip total still carries their rain.
    send(frame(4, 110, 150))
    latest = client.get(f"{V1}/sensors/latest?station_id=STN-02").json()
    assert latest["rainAccum1h"] == pytest.approx(10 * settings.MM_PER_TIP, abs=0.01)
    device = next(s for s in client.get(f"{V1}/stations").json() if s["id"] == "STN-02")["device"]
    assert device["lost_packets"] == 2 and device["rssi"] == -101


def test_failed_sensor_keeps_rain_and_reports_the_fault():
    send = lambda f: client.post(f"{V1}/sensors/lora", json={"frame": f})
    send(frame(1, 0, 60))
    send(frame(2, 120, 120, pressure="NA", flags="1"))  # 33.5 mm in the window
    latest = client.get(f"{V1}/sensors/latest?station_id=STN-02").json()
    assert latest["pressure"] is None and latest["rainfallRate"] > 100
    station = next(s for s in client.get(f"{V1}/stations").json() if s["id"] == "STN-02")
    assert station["device"]["issues"] == ["BME280 not responding"]
    assert client.get(f"{V1}/predict/status?station_id=STN-02").status_code == 200
    assert send(frame(3, 120, 180)).json()["alarm"] is True


def test_reboot_does_not_create_negative_or_repeated_rain():
    send = lambda f: client.post(f"{V1}/sensors/lora", json={"frame": f})
    send(frame(50, 400, 9000))
    send(frame(0, 2, 30))
    latest = client.get(f"{V1}/sensors/latest?station_id=STN-02").json()
    assert latest["rainAccum1h"] == pytest.approx(2 * settings.MM_PER_TIP, abs=0.01)


@pytest.mark.parametrize("bad", ["hello", "$CB,1,STN-02*00", frame(1, 1, 1)[:-1] + "Z", frame(1, 1, 1, pressure="99999")])
def test_damaged_frames_are_rejected(bad):
    with pytest.raises(FrameError):
        parse_frame(bad)


def test_ingest_key_is_enforced_when_configured(monkeypatch):
    monkeypatch.setattr(settings, "INGEST_API_KEY", "test-only-key")
    assert client.post(f"{V1}/sensors/telemetry", json=packet()).status_code == 401
    assert client.post(f"{V1}/sensors/telemetry", json=packet(), headers={"X-API-Key": "test-only-key"}).status_code == 201


def test_stats_and_health_are_counted_from_the_database():
    assert client.get(f"{V1}/stats").json()["readings_stored"] == 0
    client.post("/api/telemetry/ingest", json={
        "station_id": "STN-01", "rainfall_mm": 1, "pressure_hpa": 800, "temperature_c": 15, "humidity_pct": 70})
    stats = client.get(f"{V1}/stats").json()
    assert (stats["readings_stored"], stats["live_stations"]) == (1, 1)
    assert client.get("/health").json()["active_stations"] == 1


def test_hourly_rain_is_worked_out_when_only_a_rate_is_sent():
    for ago in (10, 5, 0):
        client.post(f"{V1}/sensors/telemetry", json=packet(minutes_ago=ago, rainfall_rate=12.0))
    latest = client.get(f"{V1}/sensors/latest?station_id=STN-02").json()
    assert latest["rainAccum1h"] == pytest.approx(2.0, abs=0.01)


def test_gauge_warning_always_matches_an_alert():
    body = packet(rainfall_rate=34.0, pressure_drop_rate=-6.8, humidity=99.0)
    assert client.post(f"{V1}/sensors/telemetry", json=body).json()["alert"]["level"] == "WATCH"
    assert client.get(f"{V1}/predict/status?station_id=STN-02").json()["risk_level"] == "WATCH"
    client.post(f"{V1}/sensors/telemetry", json=packet(rainfall_rate=70.0, pressure_drop_rate=-6.8))
    assert client.get(f"{V1}/predict/status?station_id=STN-02").json()["risk_level"] == "WARNING"


def test_hourly_summary_separates_hours():
    now = utcnow().replace(minute=30, second=0, microsecond=0) - timedelta(hours=1)
    for hours_ago, rate in ((2, 6.0), (0, 30.0)):
        for minute in (0, 10):
            at = now - timedelta(hours=hours_ago) + timedelta(minutes=minute)
            client.post(f"{V1}/sensors/telemetry", json=packet(timestamp=iso_utc(at), rainfall_rate=rate))
    rows = client.get(f"{V1}/sensors/summary?station_id=STN-02&hours=6").json()
    assert [(r["readings"], r["max_rain_rate"]) for r in rows] == [(2, 6.0), (2, 30.0)]
    assert rows[0]["rain_mm"] == pytest.approx(1.0)
    assert client.get(f"{V1}/sensors/summary?station_id=STN-03").json() == []


def test_csv_export_and_safe_file_name():
    client.post(f"{V1}/sensors/telemetry", json=packet())
    res = client.get(f"{V1}/sensors/export.csv?station_id=STN-02")
    lines = res.text.split()
    assert lines[0].startswith("timestamp,station_id,rainfall_mm") and len(lines) == 2
    assert client.get(f"{V1}/sensors/export.csv", params={"station_id": 'a"\r\nX: 1'}).status_code == 422


def raise_warning(minutes_ago):
    with SessionLocal() as db:
        crud.ensure_station(db, "STN-02")
        alert = crud.create_alert_record(db, "STN-02", "WARNING", "test")
        alert.created_at = utcnow() - timedelta(minutes=minutes_ago)
        db.commit()


def test_alert_ends_after_a_full_quiet_period():
    raise_warning(40)
    for ago in range(32, 0, -4):
        client.post(f"{V1}/sensors/telemetry", json=packet(minutes_ago=ago))
    client.post(f"{V1}/sensors/telemetry", json=packet())
    assert client.get(f"{V1}/alerts/active").json() == []
    history = client.get(f"{V1}/alerts/history").json()[0]
    assert history["resolvedAt"] and not history["acknowledged"]


@pytest.mark.parametrize("readings", [
    [(0, 1.0)],                                                  # the station was silent
    [(ago, 25.0 if ago == 12 else 1.0) for ago in range(32, -1, -4)],  # still raining hard 12 minutes ago
])
def test_alert_stays_active_without_proof_that_it_is_over(readings):
    raise_warning(40)
    for ago, rate in readings:
        client.post(f"{V1}/sensors/telemetry", json=packet(minutes_ago=ago, rainfall_rate=rate))
    assert any(a["level"] == "WARNING" for a in client.get(f"{V1}/alerts/active").json())


def test_old_database_gets_new_columns_and_keeps_its_data(tmp_path):
    old = create_engine(f"sqlite:///{(tmp_path / 'old.db').as_posix()}")
    with old.begin() as db:
        db.execute(text("CREATE TABLE alert_records (id INTEGER PRIMARY KEY, station_id VARCHAR(32), severity VARCHAR(32) "
                        "NOT NULL, description VARCHAR(512) NOT NULL, acknowledged BOOLEAN, created_at DATETIME)"))
        db.execute(text("INSERT INTO alert_records (id, severity, description) VALUES (1, 'WATCH', 'kept')"))
    assert "alert_records.resolved_at" in upgrade_database(old)
    assert upgrade_database(old) == []
    with old.connect() as db:
        assert db.execute(text("SELECT description, resolved_at FROM alert_records")).all() == [("kept", None)]
    old.dispose()


def test_rate_limit_blocks_then_recovers():
    limiter = RateLimiter(2)
    assert [limiter.retry_after("a", t) for t in (0, 1, 2)] == [0, 0, 58]
    assert limiter.retry_after("b", 2) == 0
    assert limiter.retry_after("a", 60.5) == 0


def test_too_many_readings_return_429(monkeypatch):
    monkeypatch.setattr("backend.middleware.rate_limit.rate_limiter", RateLimiter(1))
    assert client.post(f"{V1}/sensors/telemetry", json=packet()).status_code == 201
    res = client.post(f"{V1}/sensors/telemetry", json=packet(minutes_ago=1))
    assert res.status_code == 429 and int(res.headers["Retry-After"]) > 0


def test_database_failure_returns_503_without_details():
    Base.metadata.drop_all(bind=engine)
    res = client.get(f"{V1}/alerts/active")
    assert res.status_code == 503 and "alert_records" not in res.text


def test_station_calibration_changes_the_rain_amount():
    url = f"{V1}/stations/STN-02/calibration"
    assert client.put(url, json={"mm_per_tip": 27.9}).status_code == 422
    assert client.put(f"{V1}/stations/NOPE/calibration", json={"mm_per_tip": 0.2}).status_code == 404
    assert client.put(url, json={"mm_per_tip": 0.2}).status_code == 200
    client.post(f"{V1}/sensors/lora", json={"frame": frame(1, 0, 30)})
    client.post(f"{V1}/sensors/lora", json={"frame": frame(2, 10, 60)})
    assert client.get(f"{V1}/sensors/latest?station_id=STN-02").json()["rainAccum1h"] == pytest.approx(2.0)
    station = next(s for s in client.get(f"{V1}/stations").json() if s["id"] == "STN-02")
    assert station["calibrated"] and station["mm_per_tip"] == 0.2


def test_new_device_faults_are_named():
    client.post(f"{V1}/sensors/lora", json={"frame": frame(1, 0, 30, flags="70")})
    station = next(s for s in client.get(f"{V1}/stations").json() if s["id"] == "STN-02")
    assert len(station["device"]["issues"]) == 3
