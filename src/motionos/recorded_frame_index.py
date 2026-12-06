"""Build a source-bound native frame index and inexpensive analysis sample plan."""

from __future__ import annotations

import argparse
import bisect
import json
import subprocess
from fractions import Fraction
from itertools import pairwise
from pathlib import Path
from typing import Any

from .recorded_camera_intake import MODES, _signature, build_recorded_camera_receipt
from .video_alignment import file_sha256

SCHEMA_VERSION = "motionos.recorded-frame-index.v1"
MAX_SECONDS = 120
MAX_FRAMES = 30_000
MAX_BYTES = 2 * 1024**3


def _decode_frames(path: Path, stream_index: int) -> list[dict[str, Any]]:
    try:
        result = subprocess.run(
            [
                "ffprobe", "-v", "error", "-protocol_whitelist", "file",
                "-select_streams", str(stream_index), "-show_frames",
                "-show_entries", "frame=pts,best_effort_timestamp,key_frame",
                "-of", "json", str(path),
            ],
            capture_output=True, text=True, check=True, timeout=180,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError("frame decoding failed or exceeded the time budget") from exc
    if result.stderr.strip():
        raise ValueError("ffprobe reported decoding errors")
    if len(result.stdout) > 16 * 1024**2:
        raise ValueError("frame index exceeds output budget")
    try:
        frames = json.loads(result.stdout)["frames"]
    except (ValueError, KeyError, TypeError) as exc:
        raise ValueError("missing frame metadata") from exc
    if not isinstance(frames, list) or not 1 <= len(frames) <= MAX_FRAMES:
        raise ValueError("unsupported frame count")
    return frames


def _rational(value: object) -> Fraction:
    try:
        number = Fraction(str(value))
    except (ValueError, ZeroDivisionError) as exc:
        raise ValueError("missing or invalid rational timing metadata") from exc
    if number <= 0:
        raise ValueError("timing metadata must be positive")
    return number


def index_frames(
    frames: list[dict[str, Any]], time_base: str, *, sample_hz: int = 5
) -> dict[str, Any]:
    """Require real monotonic native PTS; never manufacture missing timestamps."""
    if type(sample_hz) is not int or not 1 <= sample_hz <= 30:
        raise ValueError("sample rate must be an integer from 1 to 30 Hz")
    if not 1 <= len(frames) <= MAX_FRAMES:
        raise ValueError("unsupported frame count")
    tick = _rational(time_base)
    rows: list[dict[str, Any]] = []
    pts_values: list[int] = []
    for i, frame in enumerate(frames):
        if not isinstance(frame, dict) or type(frame.get("pts")) is not int:
            raise ValueError(f"missing native PTS at decoded frame {i}")
        pts = frame["pts"]
        if pts_values and pts <= pts_values[-1]:
            raise ValueError(f"non-increasing native PTS at decoded frame {i}")
        pts_values.append(pts)
        rows.append({
            "frame_index": i,
            "pts": pts,
            "best_effort_timestamp": frame.get("best_effort_timestamp"),
            "key_frame": frame.get("key_frame") == 1,
        })
    start = pts_values[0]
    span = (pts_values[-1] - start) * tick
    if span > MAX_SECONDS:
        raise ValueError("decoded frame span exceeds pilot limit")
    # Pick nearest real frame at each target; reject gaps beyond half a sample period.
    step = Fraction(1, sample_hz)
    targets = int(span * sample_hz) + 1
    chosen: list[int] = []
    missed = 0
    for k in range(targets):
        target = start + k * step / tick
        position = bisect.bisect_left(pts_values, target)
        candidates = [i for i in (position - 1, position) if 0 <= i < len(rows)]
        best = min(candidates, key=lambda i: (abs(pts_values[i] - target), i))
        if abs(pts_values[best] - target) * tick > step / 2:
            missed += 1
        elif not chosen or best != chosen[-1]:
            chosen.append(best)
    gaps = [b - a for a, b in pairwise(pts_values)]
    return {
        "time_base": str(tick),
        "first_pts": start,
        "last_pts": pts_values[-1],
        "frame_count": len(rows),
        "observed_frame_span_s": float(span),
        "distinct_pts_step_count": len(set(gaps)),
        "max_pts_gap_s": float(max(gaps) * tick) if gaps else None,
        "frames": rows,
        "sample_plan": {
            "target_hz": sample_hz,
            "target_count": targets,
            "missed_target_count": missed,
            "selected_frame_indices": chosen,
            "selection": "nearest native PTS within half target period; deduplicated",
        },
    }


def build_frame_index(
    source: str | Path, *, sample_hz: int = 5, flight_mode: str = "unknown"
) -> dict[str, Any]:
    path = Path(source).resolve(strict=True)
    before = _signature(path)
    if before[2] > MAX_BYTES:
        raise ValueError("source exceeds 2 GiB pilot limit")
    receipt = build_recorded_camera_receipt(path, flight_mode=flight_mode)
    stream = receipt["video_stream"]
    duration = _rational(receipt["container"]["reported_duration_s"])
    if duration > MAX_SECONDS:
        raise ValueError("source exceeds 120-second pilot limit")
    tick = _rational(stream["time_base"])
    frames = _decode_frames(path, stream["index"])
    index = index_frames(frames, str(tick), sample_hz=sample_hz)
    digest, size = file_sha256(path)
    if (
        before != _signature(path)
        or digest != receipt["source_video"]["sha256"]
        or size != receipt["source_video"]["byte_count"]
    ):
        raise ValueError("source changed during frame indexing")
    return {
        "schema_version": SCHEMA_VERSION,
        "source_video": receipt["source_video"],
        "intake": receipt,
        "index": index,
        "qualification": {
            **receipt["qualification"],
            "frame_pts_indexed": True,
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--sample-hz", type=int, default=5)
    parser.add_argument("--flight-mode", choices=MODES, default="unknown")
    args = parser.parse_args(argv)
    try:
        report = build_frame_index(
            args.source, sample_hz=args.sample_hz, flight_mode=args.flight_mode
        )
    except (OSError, ValueError) as exc:
        parser.exit(2, f"frame index failed: {exc}\n")
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
