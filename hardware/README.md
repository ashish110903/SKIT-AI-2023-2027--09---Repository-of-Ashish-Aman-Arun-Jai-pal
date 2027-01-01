# Cloudburst Early Warning System - Hardware Module

Lead: Arun Sharma (Hardware Engineering)

ESP32-based autonomous sensor node with tipping bucket rain gauge, BME280 pressure sensor, SX1276 LoRa telemetry transceiver, and local buzzer/LED alarm.

- `firmware/`: sensor node. `node_logic.h` holds the logic that is also tested on a PC.
- `gateway/`: USB LoRa receiver firmware, and `serial_bridge.py`, which passes frames to the backend.
- `build_firmware.py`: compiles both with `arduino-cli`. It never uploads.

Tests: `python -m pytest hardware` (needs `g++` for the firmware logic test).

No test on a physical board has been recorded yet. See [testing and calibration](docs/testing_and_troubleshooting.md).
