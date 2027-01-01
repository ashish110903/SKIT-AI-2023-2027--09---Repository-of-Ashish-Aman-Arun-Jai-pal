# Model Limitations & Evaluation Methodology

## Scope & Disclaimer
The `ml/` module in **Cloud Burst Early Warning & Alarm System** (`SKIT/AI/2023-2027/09`) is an **educational prototype** designed for academic demonstration. It is **not** a certified meteorological or emergency warning system and must not be used for life-safety decisions without independent scientific and field validation.

## Evaluation Methodology
- Unit and reliability tests in `ml/tests/` use **synthetic sensor sequences** to verify:
  - Threshold logic (`RAINFALL_ANOMALY_THRESHOLD_MM = 28.0`, `PRESSURE_DROP_THRESHOLD_HPA = 5.0`, `HUMIDITY_HIGH_THRESHOLD = 88.0`).
  - Safe handling of missing keys, `None`, `NaN`/`Inf`, negative rainfall, and out-of-range barometric pressure (`300–1100 hPa`).
  - API validation responses (`422` for malformed/empty inputs, `503` if predictor is unavailable).

## Known Limitations
1. **No Real-World Calibration Dataset:** Thresholds are heuristic/rule-based and have not been calibrated against long-term IMD or Himalayan Doppler radar/rain-gauge datasets.
2. **Short-Window Sensitivity:** Rainfall rate estimation depends on timestamp intervals; irregular or sparse telemetry packets can distort instantaneous rate calculations.
3. **Single-Station Scope:** Current scoring evaluates readings from one station at a time without spatial correlation across neighboring nodes.
4. **Simulated training data:** The logistic model learned from shapes and ranges that were assumed, not observed. Real rain-gauge and pressure records are needed before its scores mean anything in the field.
5. **False alarms:** See `model_comparison.md`. The model's effect is limited to MODERATE for this reason.
