"""Compile the firmware with arduino-cli.

    python hardware/build_firmware.py [station-id]     sensor node (default STN-01)
    python hardware/build_firmware.py --gateway        USB LoRa gateway

arduino-cli needs the folder and the .ino file to share a name, so the sources are copied to a
temporary folder first. Nothing is uploaded to a board.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

FIRMWARE = Path(__file__).resolve().parent / "firmware"


def main():
    target = sys.argv[1] if len(sys.argv) > 1 else "STN-01"
    gateway = target == "--gateway"
    if not gateway and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,15}", target):
        sys.exit("Station ID may use up to 16 letters, digits, - and _.")
    cli = os.environ.get("ARDUINO_CLI") or shutil.which("arduino-cli")
    if not cli:
        sys.exit("arduino-cli not found. Set ARDUINO_CLI to its full path.")
    with tempfile.TemporaryDirectory() as folder:
        name = "lora_gateway" if gateway else "cloudburst_node"
        sketch = Path(folder) / name
        sketch.mkdir()
        for header in FIRMWARE.glob("*.h"):
            shutil.copy(header, sketch)
        source = (FIRMWARE.parent / "gateway" if gateway else FIRMWARE) / f"{name}.ino"
        text = source.read_text(encoding="utf-8")
        if not gateway:
            text = f'#define STATION_ID "{target}"\n' + text
        (sketch / f"{name}.ino").write_text(text, encoding="utf-8")
        command = [cli, "compile", "--fqbn", "esp32:esp32:esp32", "--warnings", "default", str(sketch)]
        return subprocess.run(command).returncode


if __name__ == "__main__":
    sys.exit(main())
