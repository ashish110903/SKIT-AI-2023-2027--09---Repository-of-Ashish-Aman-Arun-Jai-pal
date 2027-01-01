"""Dataset quality report and cleaning for station time series.

A row is a dict with station_id, timestamp, rain_mm, pressure_hpa and humidity_pct.
"""

import math
from collections import defaultdict

from ml.cloudburst_predictor import parse_time

LIMITS = {"rain_mm": (0.0, 200.0), "pressure_hpa": (300.0, 1100.0), "humidity_pct": (0.0, 100.0)}
STUCK_COUNT = 12


def _value(row, name):
    try:
        number = float(row.get(name))
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def clean_series(rows, max_gap_minutes=15, required=tuple(LIMITS)):
    """Return (clean rows in time order, quality report). Bad rows are dropped, never filled in.

    A missing value that is not in `required` stays None.
    """
    report = {"rows": len(rows), "missing": 0, "out_of_range": 0, "bad_timestamp": 0, "duplicates": 0,
              "gaps": 0, "stuck_sensor_runs": 0}
    stations = defaultdict(dict)
    for row in rows:
        try:
            time = parse_time(row["timestamp"])
        except (KeyError, TypeError, ValueError):
            report["bad_timestamp"] += 1
            continue
        values = {name: _value(row, name) for name in LIMITS}
        if any(values[name] is None for name in required):
            report["missing"] += 1
            continue
        if any(values[n] is not None and not low <= values[n] <= high for n, (low, high) in LIMITS.items()):
            report["out_of_range"] += 1
            continue
        series = stations[row.get("station_id", "")]
        if time in series:
            report["duplicates"] += 1
            continue
        series[time] = {**row, **values}

    clean = []
    for series in stations.values():
        previous, run = None, 1
        for time in sorted(series):
            row = series[time]
            if previous is not None:
                if (time - previous[0]).total_seconds() > max_gap_minutes * 60:
                    report["gaps"] += 1
                same = row["pressure_hpa"] is not None and row["pressure_hpa"] == previous[1]["pressure_hpa"]
                run = run + 1 if same else 1
                if run == STUCK_COUNT:
                    report["stuck_sensor_runs"] += 1
            previous = (time, row)
            clean.append(row)
    report["usable_rows"] = len(clean)
    return clean, report
