"""Load and check a real rainfall and pressure file.

    python -m ml.data.load_csv readings.csv [--rain COLUMN] [--time-zone +05:30] [--evaluate]

Accepts the backend export (`GET /api/v1/sensors/export.csv`) as it is. The rain column must
hold the amount since the previous row in mm, not a rate and not a running total.
"""

import argparse
import csv
import json
import statistics
import sys
from datetime import datetime, timezone

from ml.cloudburst_predictor import parse_time
from ml.data.quality import clean_series

COLUMNS = {
    "timestamp": ("timestamp", "time", "datetime", "date_time", "recorded_at"),
    "rain_mm": ("rain_mm", "rainfall_mm", "precipitation_mm", "precipitation"),
    "pressure_hpa": ("pressure_hpa", "pressure", "surface_pressure"),
    "humidity_pct": ("humidity_pct", "humidity", "relative_humidity", "relative_humidity_2m"),
}
MIN_USABLE_SHARE = 0.8


class DatasetError(ValueError):
    """The file cannot be used."""


def _zone(text):
    return datetime.fromisoformat("2000-01-01T00:00:00" + text).tzinfo


def read_rows(path, names=None, time_zone=timezone.utc):
    """Rows with the standard column names. Times without a zone are read in `time_zone`."""
    with open(path, newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        found = {(h or "").strip().lower(): h for h in reader.fieldnames or []}
        chosen = {}
        for standard, options in COLUMNS.items():
            wanted = (names or {}).get(standard)
            options = (wanted.lower(),) if wanted else options
            chosen[standard] = next((found[o] for o in options if o in found), None)
        missing = [name for name, column in chosen.items() if column is None]
        if missing:
            raise DatasetError(f"Missing columns: {', '.join(missing)}. The file has: {', '.join(found) or 'none'}.")
        station = found.get("station_id")
        rows = []
        for raw in reader:
            row = {name: (raw[column] or "").strip() for name, column in chosen.items()}
            row["station_id"] = (raw[station] or "").strip() if station else "FILE"
            try:
                time = datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00"))
                row["timestamp"] = (time if time.tzinfo else time.replace(tzinfo=time_zone)).isoformat()
            except ValueError:
                pass  # counted as a bad timestamp by clean_series
            rows.append(row)
    return rows


def check_dataset(rows):
    """Clean the rows and report whether they can be used. Returns (clean rows, report)."""
    clean, report = clean_series(rows)
    problems = []
    share = len(clean) / len(rows) if rows else 0.0
    if share < MIN_USABLE_SHARE:
        problems.append(f"Only {share:.0%} of the rows are usable.")
    steps = [
        (parse_time(b["timestamp"]) - parse_time(a["timestamp"])).total_seconds() / 60
        for a, b in zip(clean, clean[1:]) if a["station_id"] == b["station_id"]
    ]
    interval = statistics.median(steps) if steps else None
    if interval is None:
        problems.append("At least two readings from one station are needed.")
    elif interval > 15:
        problems.append(f"One reading every {interval:g} minutes is too slow. The features need 15 minutes or less.")
    rain = [r["rain_mm"] for r in clean]
    if len(rain) >= 20 and rain[-1] > rain[0] and all(b >= a for a, b in zip(rain, rain[1:])):
        problems.append("Rain never decreases, so it looks like a running total instead of an amount per row.")
    report.update(
        usable_share=round(share, 3), interval_minutes=interval, stations=len({r["station_id"] for r in clean}),
        total_rain_mm=round(sum(rain), 1), problems=problems, usable=not problems,
    )
    return clean, report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file")
    for option in ("timestamp", "rain", "pressure", "humidity"):
        parser.add_argument(f"--{option}", help=f"column name for {option}")
    parser.add_argument("--time-zone", type=_zone, default=timezone.utc, help="for times without a zone, e.g. +05:30")
    parser.add_argument("--evaluate", action="store_true", help="also test the rules and the model on this file")
    args = parser.parse_args(argv)
    names = {"timestamp": args.timestamp, "rain_mm": args.rain, "pressure_hpa": args.pressure, "humidity_pct": args.humidity}
    try:
        clean, report = check_dataset(read_rows(args.file, names, args.time_zone))
    except (OSError, UnicodeDecodeError, DatasetError) as error:
        print(f"Cannot use this file: {error}", file=sys.stderr)
        return 2
    if args.evaluate and report["usable"]:
        from ml.evaluation.replay import replay

        report["evaluation"] = replay(clean)
    print(json.dumps(report, indent=2))
    return 0 if report["usable"] else 1


if __name__ == "__main__":
    sys.exit(main())
