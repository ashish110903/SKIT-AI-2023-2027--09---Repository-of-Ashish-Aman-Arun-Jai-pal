"""Synthetic station time series for exercising the full ML pipeline.

These are simulated numbers, not weather observations. Shapes and ranges are assumptions:
a cloudburst is taken as at least 100 mm of rain in one hour. Steady monsoon rain, short
thunderstorms and pressure falls without rain are included so the classes overlap.
"""

import random
from datetime import datetime, timedelta, timezone

STEP_MINUTES = 5
STEPS = 72  # six hours
KINDS = ["calm", "monsoon", "thunderstorm", "dry_pressure_fall", "cloudburst"]
WEIGHTS = [0.34, 0.26, 0.20, 0.10, 0.10]


def make_episode(index, rng):
    kind = rng.choices(KINDS, WEIGHTS)[0]
    start = datetime(2026, 7, 1, tzinfo=timezone.utc) + timedelta(hours=6 * index)
    onset = rng.randint(24, 54)
    length = rng.randint(12, 18) if kind == "cloudburst" else rng.randint(4, 9)
    peak = {"cloudburst": rng.uniform(105, 190), "thunderstorm": rng.uniform(25, 95)}.get(kind, 0.0)
    fall = {"cloudburst": rng.uniform(1.0, 7.0), "thunderstorm": rng.uniform(0.5, 5.0),
            "dry_pressure_fall": rng.uniform(2.0, 7.0)}.get(kind, 0.0)
    lead = rng.randint(3, 9)
    base_rate = rng.uniform(3, 22) if kind == "monsoon" else rng.uniform(0, 1.5)
    base_pressure, base_humidity = rng.uniform(640, 850), rng.uniform(55, 88)
    rows, drift = [], 0.0
    for step in range(STEPS):
        drift += rng.gauss(0, 0.08)
        approach = min(max((step - (onset - lead)) / lead, 0.0), 1.0) if kind not in ("calm", "monsoon") else 0.0
        rate = max(0.0, base_rate * rng.uniform(0.3, 1.7))
        if peak and onset - 3 <= step < onset:
            rate += peak * 0.12 * rng.uniform(0.0, 1.6)
        if peak and onset <= step < onset + length:
            rate += peak * rng.uniform(0.8, 1.2)
        wet = 12 if kind == "monsoon" else 0
        rows.append({
            "episode": index, "station_id": f"SIM-{index:04d}", "kind": kind,
            "timestamp": (start + timedelta(minutes=STEP_MINUTES * step)).isoformat(),
            "rain_mm": round(rate * STEP_MINUTES / 60, 2),
            "pressure_hpa": round(base_pressure + drift - fall * approach + rng.gauss(0, 0.15), 2),
            "humidity_pct": round(min(100.0, max(20.0, base_humidity + wet + 12 * approach + rng.gauss(0, 3))), 1),
        })
    return rows


def make_dataset(episodes=600, seed=7):
    """Episodes with a few injected sensor faults, so cleaning is exercised too."""
    rng, rows = random.Random(seed), []
    for index in range(episodes):
        for row in make_episode(index, rng):
            draw = rng.random()
            if draw < 0.004:
                row["pressure_hpa"] = None
            elif draw < 0.006:
                row["humidity_pct"] = 140.0
            rows.append(row)
            if 0.006 <= draw < 0.008:
                rows.append(dict(row))
    return rows
