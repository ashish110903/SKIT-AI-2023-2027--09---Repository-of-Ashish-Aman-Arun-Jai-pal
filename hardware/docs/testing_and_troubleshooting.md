# Hardware testing, calibration and troubleshooting

> Educational prototype (`SKIT/AI/2023-2027/09`), not a certified warning device.

## Status on 1 January 2027

| Check | Status | Notes |
|---|---|---|
| Firmware compiles for ESP32 | **Done** | Node and gateway, `esp32:esp32` core 3.3.5, `python hardware/build_firmware.py` |
| Firmware logic on a PC | **Done** | `hardware/tests/host_tests.cpp` runs the same `node_logic.h` that is compiled for the board |
| USB bridge logic | **Done** | `hardware/tests/test_serial_bridge.py` |
| Test on a real ESP32, BME280, rain gauge and SX1276 | **Not done** | Use the checklist below |
| LoRa range and battery life outdoors | **Not verified** | `field_range_tests.md` lists range figures, but the repository has no raw log or photo to support them |

## Wiring points to check first

- **GPIO34 has no internal pull-up.** Fit 10k from GPIO34 to 3.3 V, or the rain count will be random.
- **SX1276 RESET goes to GPIO14.** This connection is new; the other LoRa pins are as in `pinout_power_budget.md`.
- Attach the LoRa antenna before power is applied.
- Check the current WPC rules for the frequency and power before transmitting, and use a matching module and antenna.

## Bench checklist

Record the result, date, tester and evidence (photo or serial log) for each row.

| # | Test | Expected | Result | Date | Tester / evidence |
|---|---|---|---|---|---|
| 1 | Power on and open the serial monitor at 115200 | `[INIT] ... bme280=OK lora=OK` | | | |
| 2 | Disconnect the BME280 | `NA,NA,NA` and flag 1 in the next packet; dashboard shows the fault | | | |
| 3 | Reconnect the BME280 | Readings return within about 90 seconds without a reset | | | |
| 4 | Compare with a trusted thermometer and station pressure | Within 1 C and 2 hPa | | | |
| 5 | Tip the bucket 20 times by hand | Tip total rises by exactly 20 | | | |
| 6 | Stop the gateway for 2 minutes, then start it | Retries, growing pauses, then recovery; no rain is lost | | | |
| 7 | Disconnect the SX1276 and restart | `lora=FAIL`; no false success | | | |
| 8 | Send a test warning from the backend | Buzzer and LED start, then stop after acknowledgement | | | |
| 9 | Type `diag`, then complete one calibration and restart the node | The saved mm per tip is still shown | | | |
| 10 | Run for 24 hours | No restart; note the lost-packet count from `/api/v1/stations` | | | |

## Rain gauge calibration

1. Measure the funnel opening and calculate its area in cm2.
2. Open the serial monitor at 115200 (line ending: New Line) and type `cal start`. Rain is not counted until the calibration ends, so the water cannot raise a false alarm.
3. Pour a measured amount of water (for example 200 ml) slowly, over at least 20 minutes.
4. Type `cal stop <water ml> <funnel cm2>`, for example `cal stop 200 100`. The node calculates mm per tip and keeps it after a restart.
5. Repeat three times. Save the average with `set mmtip <value>`.
6. Send the same value to the backend with the `PUT` request that the node prints. Both need it: the node for its own alarm, the backend for the stored rain.

Formula: `water_ml * 10 / area_cm2 / tips`. Example: 200 ml, 100 cm2 and 72 tips give 0.278 mm per tip. A calibration that is not finished ends by itself after one hour.

## Diagnostics

Type `diag` in the serial monitor. It shows the last reset reason, free memory, BME280 readings, tip count and switch state, calibration value, radio state and battery.

| Shown on the dashboard | Meaning | What to do |
|---|---|---|
| BME280 not responding | No I2C answer | Check wiring and 3.3 V |
| BME280 readings are not changing | The same three values for an hour | Restart, then replace the sensor |
| Rain gauge calibration running | `cal start` was used | Finish with `cal stop` |
| Node restarted after a program fault | The watchdog restarted a stopped program | Note when it happens and check the power supply |

## How the link recovers

Each packet is sent up to three times, 3 seconds apart. After that the radio is restarted with pauses that grow from 5 seconds to 5 minutes. The packet carries the running tip total, so rain that falls during an outage is included when the link returns. The local alarm works without the radio.

## Known limits

- Battery voltage is sent as `NA` until a divider is fitted and `BATTERY_PIN` is set.
- The node stays awake so that no rain tip is missed. The battery estimate in `power_benchmark.py` assumes deep sleep and does not apply.
- Frames have a checksum but no encryption or sender authentication.
