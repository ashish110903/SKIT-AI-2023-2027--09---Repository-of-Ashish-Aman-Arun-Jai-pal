"""Firmware frame code -> USB bridge -> running HTTP backend -> ML -> alert -> acknowledgement to the node."""

import importlib.util
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
STATION = "STN-02"


@pytest.fixture(scope="module")
def chain(tmp_path_factory):
    compiler = shutil.which("g++")
    if not compiler:
        pytest.skip("No C++ compiler found")
    folder = tmp_path_factory.mktemp("chain")
    tool = folder / "frame_tool.exe"
    subprocess.run([compiler, "-std=c++17", "-static", str(Path(__file__).with_name("frame_tool.cpp")), "-o", str(tool)],
                   check=True, timeout=60)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{(folder / 'test.db').as_posix()}"}
    env.pop("INGEST_API_KEY", None)
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.main:app", "--port", str(port), "--log-level", "warning"],
                              cwd=ROOT, env=env)
    api = f"http://127.0.0.1:{port}/api/v1"
    spec = importlib.util.spec_from_file_location("serial_bridge", ROOT / "hardware/gateway/serial_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bridge)

    def get(path):
        with urllib.request.urlopen(api + path, timeout=5) as r:
            return json.load(r)

    def run(*args):
        return subprocess.run([str(tool), *map(str, args)], capture_output=True, text=True, check=True).stdout.strip()

    def send(seq, tips, pressure):
        frame = run("build", STATION, seq, seq * 30, tips, pressure)
        reply = bridge.handle_line(f"RX,-96,7.25,{frame}", api)
        assert reply.startswith("TX,")
        return run("ack", STATION, seq, reply[3:].strip())

    try:
        for _ in range(100):
            try:
                get("/stats")
                break
            except OSError:
                time.sleep(0.1)
        yield send, get, api, bridge
    finally:
        server.terminate()
        server.wait(10)


def test_sensor_packet_to_alarm_and_back(chain):
    send, get, api, bridge = chain
    assert send(1, 100, 6520) == "0"
    assert get(f"/predict/status?station_id={STATION}")["risk_level"] == "NORMAL"

    # 110 tips = 30.7 mm within the 15-minute window = 123 mm/h
    assert send(2, 210, 6508) == "1", "the node must be told to sound its alarm"
    latest = get(f"/sensors/latest?station_id={STATION}")
    assert latest["rainfallRate"] == pytest.approx(110 * 0.2794 * 4, abs=0.05)
    status = get(f"/predict/status?station_id={STATION}")
    assert status["risk_level"] in ("WATCH", "WARNING")
    assert status["ml_assessment"]["model"]["score"] is not None, "the trained model must be in use"

    alert = get("/alerts/active")[0]
    assert alert["level"] == "WARNING"
    bridge.post_json(f"{api}/alerts/{alert['id']}/ack", {})
    assert send(3, 210, "NA") == "0", "the alarm stops after the operator acknowledges"
    device = next(s for s in get("/stations") if s["id"] == STATION)["device"]
    assert device["issues"] == ["BME280 not responding"]
