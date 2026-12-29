"""Local descriptive field evidence. Never a hardware qualification receipt."""

import itertools
import json
import re
from collections import defaultdict
from datetime import datetime
from math import hypot, isfinite
from statistics import median

from .session import SessionReader

BOUTS = {
    "ski": "descent",
    "mountain_bike": "trail_section",
    "skateboard": "line",
    "longboard": "run",
    "scooter": "run",
    "bouldering": "attempt",
    "soccer": "drill",
    "trail_run": "lap",
}
GNSS, HR, IMU, VIDEO = "/body/gnss", "/body/watch/hr", "/body/watch/imu", "/camera/pose3d"


def number(x, *, zero=False):
    if type(x) not in (float, int) or not isfinite(x) or x < 0 or (not zero and not x):
        raise ValueError("invalid measurement")
    return x


def samples(reader, topic, windows, margin):
    m = reader.manifest
    devices = [d.device_id for d in m.devices if topic in d.streams]
    previous = -1
    i = count = 0
    for event in reader.iter_stream(topic):
        t = event.session_time_ns
        if (
            devices != [event.device_id]
            or event.stream != topic
            or event.session_id != m.session_id
            or t is None
            or t <= previous
            or not event.sync_quality
        ):
            raise ValueError(f"ambiguous device or clock for {topic}")
        previous = t
        count += 1
        while i < len(windows) and t >= windows[i][1]:
            i += 1
        if i < len(windows) and windows[i][0] + margin <= t < windows[i][1] - margin:
            yield i, event
    if count != reader.index["streams"].get(topic, {}).get("count", 0):
        raise ValueError("journal count mismatch")


def ground(events, sport, duration, metrics):
    distance = elapsed = uncertainty = moving = 0
    count = 0
    prev = None
    for i, event in events:
        count += 1
        speed = number(event.payload["speed_mps"], zero=True)
        error = number(event.payload["speed_error_mps"])
        if prev and prev[0] == i and event.sequence == prev[1].sequence + 1:
            dt = (event.session_time_ns - prev[1].session_time_ns) / 1e9
            if dt <= 2:
                elapsed += dt
                distance += dt * (speed + prev[2]) / 2
                uncertainty += dt * (error + prev[3]) / 2
                if speed > error and prev[2] > prev[3]:
                    moving += dt
        prev = i, event, speed, error
    coverage = elapsed / duration
    if elapsed and sport != "bouldering":
        metrics["observed_distance_m"] = distance
        if coverage >= 0.8:
            metrics["mean_speed_mps"] = distance / elapsed
            if sport == "soccer":
                metrics["moving_fraction"] = moving / elapsed
            if sport == "trail_run" and distance > uncertainty:
                metrics["pace_s_per_km"] = 1000 * elapsed / distance
    return count, coverage, uncertainty if elapsed else None


def summarize(reader, spec):
    m = reader.manifest
    error = number(spec["boundary_error_ms"])
    margin = error * 1e6
    windows = spec["active_ns"]
    durations = []
    last = 0
    for start, end in windows:
        if type(start) != int or type(end) != int or start < last or end - start <= 2 * margin:
            raise ValueError("invalid, overlapping or unresolved bout")
        durations.append((end - start) / 1e9)
        last = end
    if not durations:
        raise ValueError("no marked bouts")
    metrics = {"median_bout_s": median(durations)}
    if m.sport == "bouldering" and len(windows) > 1:
        metrics["median_inter_attempt_s"] = median(
            (b[0] - a[1]) / 1e9 for a, b in itertools.pairwise(windows)
        )
    counts = {}
    for topic in (HR, IMU, VIDEO):
        values = []
        for _, event in samples(reader, topic, windows, margin):
            p = event.payload
            if topic == HR:
                values.append(number(p["bpm"]))
            elif topic == IMU:
                values.append(number(hypot(p["gx"], p["gy"], p["gz"]), zero=True))
            else:
                values.append(1)
        counts[topic] = len(values)
        if values and topic != VIDEO:
            metrics["median_hr_bpm" if topic == HR else "median_wrist_rate_rad_s"] = median(values)
    counts[GNSS], coverage, contribution = ground(
        samples(reader, GNSS, windows, margin), m.sport, sum(durations), metrics
    )
    row = {
        "session": m.session_id,
        "utc": m.created_at_utc,
        "bouts": len(windows),
        "bout_error_s": 2 * error / 1000,
        "samples": counts,
        "gnss_coverage": coverage,
        "speed_error_contribution_m": contribution,
        "metrics": metrics,
    }
    if "klip_sha256" in spec:
        if not re.fullmatch("[a-f0-9]{64}", spec["klip_sha256"]):
            raise ValueError("invalid KLIP file digest")
        row["klip_sha256"] = spec["klip_sha256"]
    return row


def compare(rows):
    history = defaultdict(list)
    sessions = []
    for _, row in sorted(rows.items()):
        row["comparison"] = {}
        for key, value in row["metrics"].items():
            if key == "observed_distance_m":
                continue
            prior = history[key]
            if len(prior) >= 3:
                center = median(prior)
                row["comparison"][key] = {
                    "n": len(prior),
                    "baseline": center,
                    "mad": median(abs(x - center) for x in prior),
                    "delta": value - center,
                }
            prior.append(value)
        sessions.append(row)
    return sessions


def field_profile(paths):
    groups = defaultdict(dict)
    athletes, seen = set(), set()
    for path in paths:
        reader = SessionReader(path)
        m = reader.manifest
        spec = json.loads(
            (reader.root / "metadata/field_profile_v1.json").read_text(encoding="utf8")
        )
        if (
            m.sport not in BOUTS
            or m.mode != "field"
            or reader.index["session_id"] != m.session_id
            or spec["session_id"] != m.session_id
        ):
            raise ValueError("expected matching marked field session")
        athletes.add(m.athlete_id)
        if not m.athlete_id.strip() or len(athletes) > 1 or m.session_id in seen:
            raise ValueError("mixed athletes or duplicate session")
        seen.add(m.session_id)
        context = tuple(spec[k] for k in ("protocol", "equipment", "calibration", "source"))
        if not all(isinstance(v, str) and v.strip() for v in context):
            raise ValueError("missing context")
        if context[-1] not in ("synthetic", "recorded") or (
            "generator" in m.metadata and context[-1] != "synthetic"
        ):
            raise ValueError("invalid provenance")
        stamp = datetime.fromisoformat(m.created_at_utc)
        rows = groups[m.sport, *context]
        if stamp.tzinfo is None or stamp in rows:
            raise ValueError("ambiguous session chronology")
        rows[stamp] = summarize(reader, spec)
    result = [
        {
            "sport": sport,
            "bout": BOUTS[sport],
            "protocol": protocol,
            "equipment": equipment,
            "calibration": calibration,
            "source": source,
            "sessions": compare(rows),
        }
        for (sport, protocol, equipment, calibration, source), rows in sorted(groups.items())
    ]
    return {"schema": "motionos.field-profile.v1", "status": "exploratory", "groups": result}
