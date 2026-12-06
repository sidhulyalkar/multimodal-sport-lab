"""Offline, source-bound intake for recorded camera footage (not pose or sync)."""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path
from typing import Any

from .video_alignment import file_sha256

SCHEMA_VERSION = "motionos.recorded-camera-intake.v1"
MODES = ("hover", "follow", "orbit", "side_track", "manual", "unknown")


def _signature(path: Path) -> tuple[int, int, int, int]:
    stat = path.stat()
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns


def _probe(path: Path) -> dict[str, Any]:
    try:
        result = subprocess.run(
            [
                "ffprobe", "-v", "error", "-protocol_whitelist", "file",
                "-select_streams", "V:0", "-show_entries",
                (
                    "stream=index,codec_name,width,height,time_base,start_pts,duration_ts,"
                    "avg_frame_rate,r_frame_rate:stream_side_data=rotation:"
                    "stream_tags=rotate:format=duration,format_name"
                ),
                "-of", "json", str(path),
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except FileNotFoundError as exc:
        raise ValueError("ffprobe is required for recorded-video intake") from exc
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise ValueError("video metadata could not be read") from exc
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise ValueError("invalid ffprobe metadata") from exc
    if not isinstance(data, dict):
        raise ValueError("invalid ffprobe metadata")  # noqa: TRY004 -- malformed external data
    return data


def build_recorded_camera_receipt(
    source: str | Path, *, flight_mode: str = "unknown"
) -> dict[str, Any]:
    """Inspect one original local movie; do not copy, decode, or alter it."""
    if flight_mode not in MODES:
        raise ValueError("unsupported declared flight mode")
    path = Path(source).resolve(strict=True)
    if not path.is_file() or path.suffix.lower() not in {".mp4", ".mov", ".m4v"}:
        raise ValueError("expected a local MP4, MOV, or M4V video")
    before = _signature(path)
    if before[2] <= 0:
        raise ValueError("empty video")
    data = _probe(path)
    streams = data.get("streams")
    if not isinstance(streams, list) or len(streams) != 1:
        raise ValueError("expected one selected playable video stream")
    stream = streams[0]
    if not isinstance(stream, dict):
        raise ValueError("invalid video stream metadata")  # noqa: TRY004 -- malformed external data
    for field in ("width", "height"):
        value = stream.get(field)
        if type(value) is not int or value <= 0:
            raise ValueError(f"missing or invalid video {field}")
    index = stream.get("index")
    if type(index) is not int or index < 0:
        raise ValueError("missing or invalid video stream index")
    digest, size = file_sha256(path)
    if before != _signature(path) or size != before[2]:
        raise ValueError("source changed during intake")
    container = data.get("format")
    if not isinstance(container, dict):
        container = {}
    fields = (
        "index", "codec_name", "width", "height", "time_base", "start_pts",
        "duration_ts", "avg_frame_rate", "r_frame_rate",
    )
    tags = stream.get("tags")
    side_data = stream.get("side_data_list")
    rotations = [
        item["rotation"] for item in side_data
        if isinstance(item, dict) and "rotation" in item
    ] if isinstance(side_data, list) else []
    return {
        "schema_version": SCHEMA_VERSION,
        "source_video": {"sha256": digest, "byte_count": size},
        "source_kind": "external_recorded",
        "camera_motion": "unknown_or_moving",
        "declared_flight_mode": flight_mode,
        "video_stream": {field: stream.get(field) for field in fields},
        "rotation_metadata": {
            "display_matrix_degrees": rotations,
            "rotate_tag": tags.get("rotate") if isinstance(tags, dict) else None,
        },
        "container": {
            "format_name": container.get("format_name"),
            "reported_duration_s": container.get("duration"),
        },
        "qualification": {
            "frame_pts_indexed": False,
            "watch_aligned": False,
            "camera_calibrated": False,
            "metric_geometry_qualified": False,
            "physical_capture_qualified": False,
            "training_ready": False,
        },
        "next_stage": "index_native_frame_pts_and_screen_pose_quality",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--flight-mode", choices=MODES, default="unknown")
    args = parser.parse_args(argv)
    try:
        receipt = build_recorded_camera_receipt(args.source, flight_mode=args.flight_mode)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"intake failed: {exc}\n")
    print(json.dumps(receipt, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
