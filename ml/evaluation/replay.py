"""Replay a cleaned station series through the run-time code and score it by event.

This is the same `assess` function the backend calls, so it also works on real data.
"""

from collections import defaultdict
from datetime import timedelta

from ml.cloudburst_predictor import parse_time
from ml.inference import assess

EVENT_MM = 100.0  # IMD describes a cloudburst as about 100 mm in one hour
HOUR = timedelta(hours=1)
LEAD, GRACE = timedelta(minutes=30), timedelta(minutes=15)
QUIET = timedelta(hours=1)  # alarms closer together than this count as one


def find_events(rows, times):
    """(start, end) of every period in which one hour holds at least EVENT_MM of rain."""
    events, end, total = [], 0, 0.0
    for i, start in enumerate(times):
        while end < len(rows) and times[end] < start + HOUR:
            total += rows[end]["rain_mm"]
            end += 1
        if total >= EVENT_MM:
            # The dry start and end of the window are not part of the event.
            heavy = [t for r, t in zip(rows[i:end], times[i:end]) if r["rain_mm"] >= 0.02 * EVENT_MM] or [start]
            if events and heavy[0] <= events[-1][1]:
                events[-1] = (events[-1][0], max(events[-1][1], heavy[-1]))
            else:
                events.append((heavy[0], heavy[-1]))
        total -= rows[i]["rain_mm"]
    return events


def _score(alarms, events):
    detected = sum(any(start - LEAD <= t <= start + GRACE for t in alarms) for start, _ in events)
    early = sum(any(start - LEAD <= t < start for t in alarms) for start, _ in events)
    false, last = 0, None
    for time in alarms:
        if any(start - LEAD <= time <= end + HOUR for start, end in events):
            continue
        if last is None or time - last > QUIET:
            false += 1
        last = time
    return {"detected": detected, "detected_before_start": early, "missed": len(events) - detected, "false_alarms": false}


def _by_station(rows):
    stations = defaultdict(list)
    for row in rows:
        stations[row.get("station_id", "")].append(row)
    return stations


def events_by_station(rows):
    return {name: find_events(s, [parse_time(r["timestamp"]) for r in s]) for name, s in _by_station(rows).items()}


def replay(rows, truth=None):
    """Score the rules and the exported model on rows from `clean_series`.

    `truth` can hold events found in better data. Events of stations without rows count as missed.
    """
    stations = _by_station(rows)
    truth = events_by_station(rows) if truth is None else truth
    totals = {name: dict.fromkeys(("detected", "detected_before_start", "missed", "false_alarms"), 0)
              for name in ("rules", "model")}
    event_count, hours = sum(map(len, truth.values())), 0.0
    for name in set(truth) - set(stations):
        for total in totals.values():
            total["missed"] += len(truth[name])
    for station, series in stations.items():
        times = [parse_time(r["timestamp"]) for r in series]
        events = truth.get(station, [])
        hours += (times[-1] - times[0]).total_seconds() / 3600
        alarms, first = {"rules": [], "model": []}, 0
        for i, now in enumerate(times):
            while times[first] < now - HOUR:
                first += 1
            result = assess(series[first:i + 1])
            if result["risk_level"] in ("HIGH", "CRITICAL"):
                alarms["rules"].append(now)
            if result["model"]["flagged"]:
                alarms["model"].append(now)
        for name, found in alarms.items():
            for key, value in _score(found, events).items():
                totals[name][key] += value
    report = {"cloudburst_events": event_count, "station_hours": round(hours, 1), **totals}
    if event_count == 0:
        report["note"] = "No hour with 100 mm of rain, so only false alarms can be measured."
    elif event_count < 30:
        report["note"] = "Fewer than 30 events. Treat the detection figures as rough."
    return report
