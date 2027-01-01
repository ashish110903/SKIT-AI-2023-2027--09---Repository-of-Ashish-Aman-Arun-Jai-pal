"""Loading, checking and replaying station files."""

from datetime import datetime, timedelta, timezone

import pytest

from ml.data.load_csv import DatasetError, check_dataset, main, read_rows
from ml.evaluation.replay import events_by_station, replay
from ml.evaluation.robustness import CONDITIONS, lost_packets, run_condition
from ml.inference import assess

T0 = datetime(2026, 7, 1, tzinfo=timezone.utc)


def rows(rain, station="A", step=5):
    return [{"station_id": station, "timestamp": (T0 + timedelta(minutes=step * i)).isoformat(), "rain_mm": r,
             "pressure_hpa": 800 - 0.1 * i, "humidity_pct": 90} for i, r in enumerate(rain)]


def write(path, header, lines):
    path.write_text("\n".join([header, *lines]) + "\n", encoding="utf-8")
    return path


def test_backend_export_is_read_and_faults_are_counted(tmp_path):
    lines = [f"2027-01-01T0{i // 12}:{i % 12 * 5:02}:00+00:00,STN-01,0.2,{800 + i * 0.1:.1f},9,80" for i in range(30)]
    lines += ["2027-01-01T05:00:00+00:00,STN-01,0.2,,9,80", "not a time,STN-01,0,800,9,80"]
    file = write(tmp_path / "a.csv", "timestamp,station_id,rainfall_mm,pressure_hpa,temperature_c,humidity_pct", lines)
    clean, report = check_dataset(read_rows(file))
    assert (len(clean), report["missing"], report["bad_timestamp"], report["usable"]) == (30, 1, 1, True)
    assert report["interval_minutes"] == 5 and report["total_rain_mm"] == 6.0
    assert main([str(file), "--evaluate"]) == 0


def test_column_names_and_local_time(tmp_path):
    file = write(tmp_path / "b.csv", "Time,Rain (mm),pressure,humidity", ["2026-07-01 05:30:00,1,800,80"])
    with pytest.raises(DatasetError, match="rain_mm"):
        read_rows(file)
    zone = timezone(timedelta(hours=5, minutes=30))
    row = read_rows(file, {"rain_mm": "Rain (mm)"}, zone)[0]
    assert datetime.fromisoformat(row["timestamp"]) == T0


def test_unsuitable_files_are_refused(tmp_path, capsys):
    assert "too slow" in check_dataset(rows([1] * 10, step=60))[1]["problems"][0]
    assert any("running total" in p for p in check_dataset(rows(range(30)))[1]["problems"])
    assert main([str(tmp_path / "missing.csv")]) == 2
    assert main([str(write(tmp_path / "empty.csv", "timestamp,rain_mm,pressure,humidity", []))]) == 1


def test_event_is_found_and_scored():
    series = rows([0] * 24 + [12] * 12 + [0] * 24)
    (start, end), = events_by_station(series)["A"]
    assert start == T0 + timedelta(minutes=120) and end < T0 + timedelta(minutes=185)
    result = replay(series)
    assert result["cloudburst_events"] == result["rules"]["detected"] == 1
    assert replay(rows([0.1] * 40))["rules"]["false_alarms"] == 0
    assert replay([], events_by_station(series))["model"]["missed"] == 1


def test_lost_packets_do_not_lose_rain():
    import random
    source = rows([1.0] * 200)
    kept = lost_packets(source, random.Random(1))
    assert len(kept) < 170 and sum(r["rain_mm"] for r in kept) >= 190


@pytest.mark.parametrize("name", list(CONDITIONS))
def test_every_fault_condition_runs(name):
    result = run_condition(name, episodes=6)[1]
    assert {"rules", "model"} <= set(result)


def test_rain_still_counts_when_the_pressure_sensor_fails():
    heavy = [{**r, "pressure_hpa": None} for r in rows([9] * 13)]
    result = assess(heavy)
    assert result["risk_level"] == "HIGH" and result["pressure_missing"]
    halfway = rows([0] * 8 + [12] * 5)
    assert assess(halfway[:8] + [{**r, "pressure_hpa": None} for r in halfway[8:]])["risk_level"] != "LOW"
    assert assess([{**r, "pressure_hpa": None} for r in rows([0.1] * 13)])["risk_level"] == "LOW"
