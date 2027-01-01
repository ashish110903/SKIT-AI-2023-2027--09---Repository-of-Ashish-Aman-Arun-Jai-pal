import importlib.util
import urllib.error
from pathlib import Path

PATH = Path(__file__).resolve().parents[1] / "gateway" / "serial_bridge.py"
spec = importlib.util.spec_from_file_location("serial_bridge", PATH)
bridge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)


def test_frame_is_forwarded_and_acknowledged():
    calls = []

    def send(url, body):
        calls.append((url, body))
        return {"ack": "$AK,1,STN-01,1,0*00"}

    assert bridge.handle_line("RX,-97,6.25,$CB,1,STN-01*00\n", "http://x/api/v1", send) == "TX,$AK,1,STN-01,1,0*00\n"
    assert calls == [("http://x/api/v1/sensors/lora", {"rssi": -97, "snr": 6.25, "frame": "$CB,1,STN-01*00"})]


def test_nothing_is_acknowledged_when_the_backend_fails():
    def refuse(url, body):
        raise urllib.error.HTTPError(url, 422, "bad", {}, None)

    def offline(url, body):
        raise OSError("refused")

    for send in (refuse, offline):
        assert bridge.handle_line("RX,-97,6.25,$X*00", "http://x", send) is None


def test_other_lines_are_ignored():
    for line in ("INFO,radio ready", "", "RX,a,b,c", "RX,1"):
        assert bridge.handle_line(line, "http://x", None) is None
