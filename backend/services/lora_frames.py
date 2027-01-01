"""LoRa text frames shared with hardware/firmware/node_logic.h.

Uplink:   $CB,1,<station>,<seq>,<uptime_s>,<tips_total>,<hPa x10>,<C x10>,<RH x10>,<battery_mV>,<flags hex>*<CS>
Downlink: $AK,1,<station>,<seq>,<alarm 0|1>*<CS>

CS is the XOR of every byte between "$" and "*", as two hex digits. A sensor value
that could not be read is sent as NA, never as a made-up number.
"""

import re
from dataclasses import dataclass
from typing import Optional

FLAG_BME_FAIL = 0x01
FLAG_LORA_RECOVERED = 0x02
FLAG_LOW_BATTERY = 0x04
FLAG_ALARM_ACTIVE = 0x08
FLAG_BME_STUCK = 0x10
FLAG_CALIBRATING = 0x20
FLAG_RESET_AFTER_HANG = 0x40


class FrameError(ValueError):
    """The frame is damaged or not understood."""


@dataclass(frozen=True)
class NodeFrame:
    station_id: str
    sequence: int
    uptime_s: int
    tips_total: int
    pressure_hpa: Optional[float]
    temperature_c: Optional[float]
    humidity_pct: Optional[float]
    battery_mv: Optional[int]
    flags: int


def checksum(body: str) -> str:
    value = 0
    for byte in body.encode("ascii"):
        value ^= byte
    return f"{value:02X}"


def _number(text: str, low: int, high: int, name: str) -> int:
    if not re.fullmatch(r"-?\d{1,10}", text):
        raise FrameError(f"{name} is not a whole number")
    value = int(text)
    if not low <= value <= high:
        raise FrameError(f"{name} is out of range")
    return value


def _optional(text: str, low: int, high: int, name: str) -> Optional[int]:
    return None if text == "NA" else _number(text, low, high, name)


def parse_frame(frame: str) -> NodeFrame:
    match = re.fullmatch(r"\$([ -)+-~]+)\*([0-9A-Fa-f]{2})", frame.strip("\r\n"))
    if not match:
        raise FrameError("frame markers are missing")
    body, received = match.groups()
    if checksum(body) != received.upper():
        raise FrameError("checksum mismatch")
    parts = body.split(",")
    if len(parts) != 11 or parts[0] != "CB" or parts[1] != "1":
        raise FrameError("unsupported frame type or version")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,15}", parts[2]):
        raise FrameError("station ID is invalid")
    if not re.fullmatch(r"[0-9A-Fa-f]{1,2}", parts[10]):
        raise FrameError("flags are invalid")
    pressure = _optional(parts[6], 3000, 11000, "pressure")
    temperature = _optional(parts[7], -400, 850, "temperature")
    humidity = _optional(parts[8], 0, 1000, "humidity")
    return NodeFrame(
        station_id=parts[2],
        sequence=_number(parts[3], 0, 65535, "sequence"),
        uptime_s=_number(parts[4], 0, 2**32 - 1, "uptime"),
        tips_total=_number(parts[5], 0, 2**32 - 1, "tip count"),
        pressure_hpa=None if pressure is None else pressure / 10,
        temperature_c=None if temperature is None else temperature / 10,
        humidity_pct=None if humidity is None else humidity / 10,
        battery_mv=_optional(parts[9], 0, 20000, "battery"),
        flags=int(parts[10], 16),
    )


def build_ack(station_id: str, sequence: int, alarm: bool) -> str:
    body = f"AK,1,{station_id},{sequence},{int(alarm)}"
    return f"${body}*{checksum(body)}"
