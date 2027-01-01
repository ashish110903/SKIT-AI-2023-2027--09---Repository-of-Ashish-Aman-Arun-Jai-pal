"""How the run-time assessment behaves when sensors or the radio have problems.

    python -m ml.evaluation.robustness

Uses new simulated episodes that were not used for training. Not weather observations.
"""

import json
import random
from concurrent.futures import ProcessPoolExecutor
from itertools import groupby
from pathlib import Path

from ml.data.quality import LIMITS, clean_series
from ml.data.synthetic_series import make_dataset
from ml.evaluation.replay import events_by_station, replay

REPORT_PATH = Path(__file__).with_name("robustness_results.json")
SEED = 2027  # the training data uses seed 7


def lost_packets(rows, rng, share=0.3):
    """The node sends a running tip total, so rain of a lost packet arrives with the next one."""
    out = []
    for _, series in groupby(rows, key=lambda r: r["station_id"]):
        waiting = 0.0
        for row in series:
            waiting += row["rain_mm"]
            if rng.random() >= share:
                out.append({**row, "rain_mm": round(waiting, 2)})
                waiting = 0.0
    return out


def noisy_pressure(rows, rng, spread=1.0):
    return [{**r, "pressure_hpa": r["pressure_hpa"] and r["pressure_hpa"] + rng.gauss(0, spread)} for r in rows]


def partly_blocked_gauge(rows, rng, share=0.5):
    return [{**r, "rain_mm": r["rain_mm"] * share} for r in rows]


def pressure_sensor_failed(rows, rng):
    return [{**r, "pressure_hpa": None} for r in rows]


CONDITIONS = {
    "normal": lambda rows, rng: rows,
    "30% of packets lost": lost_packets,
    "pressure noise of 1 hPa": noisy_pressure,
    "rain gauge half blocked": partly_blocked_gauge,
    "pressure sensor failed": pressure_sensor_failed,
}


def run_condition(name, episodes=300, seed=SEED):
    source = make_dataset(episodes, seed)
    # True events come from the undamaged data: a blocked gauge must not hide the cloudburst it missed.
    truth = events_by_station(clean_series(source)[0])
    required = ("rain_mm",) if name == "pressure sensor failed" else tuple(LIMITS)
    clean, quality = clean_series(CONDITIONS[name](source, random.Random(seed)), required=required)
    return name, {"usable_rows": quality["usable_rows"], **replay(clean, truth)}


def main():
    with ProcessPoolExecutor(3) as pool:
        results = dict(pool.map(run_condition, CONDITIONS))
    report = {"data": "SYNTHETIC - simulated series, not weather observations", "seed": SEED, "conditions": results}
    REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    for name, r in results.items():
        print(f"{name:26} events {r['cloudburst_events']:3}  rules {r['rules']}  model {r['model']}")


if __name__ == "__main__":
    main()
