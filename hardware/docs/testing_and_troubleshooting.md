# Hardware Testing & Troubleshooting Guide

> **Prototype Disclaimer:** This hardware design (`SKIT/AI/2023-2027/09`) is an **educational prototype**, not a certified emergency warning system.

## Verification Status Matrix
| Check Category | Current Status | Notes |
|---|---|---|
| Firmware Compilation (`cloudburst_node.ino`) | **UNVERIFIED** | `pio` (PlatformIO) / `arduino-cli` toolchain not installed in current environment |
| Software Simulation (`hardware/tests/`) | **VERIFIED** | Python simulation tests for calibration, LoRa packet framing, timeout recovery, and alarm state |
| Physical Hardware Testing (ESP32 + BME280 + SX1276) | **PENDING** | Bench test on physical microcontroller and sensors not yet executed |
| Field Validation (Hilly-region LoRa range) | **PENDING** | Outdoor range and power-budget field test not yet executed |

## Preserved Pin Configuration (`ESP32-WROOM-32`)
- `RAIN_PIN`: GPIO `34` (`INPUT_PULLUP`)
- `BUZZER_PIN`: GPIO `26` (`OUTPUT`)
- `LED_PIN`: GPIO `25` (`OUTPUT`)

## Serial Diagnostics & Troubleshooting
- `[INIT]` messages confirm GPIO setup and prototype diagnostic hook status at `115200` baud.
- `[LORA][ERR] Missing framing delimiters` indicates corrupt or truncated LoRa frames (must start with `$` and end with `\n`).
- `[LORA][WARN] ACK timeout` tracks retries up to `LORA_MAX_RETRIES = 3` before marking `lora=DEGRADED` and resetting retry state.
- `[ALARM][ON]` / `[ALARM][RESET]` track buzzer/LED activation and cooldown/manual reset behavior.
