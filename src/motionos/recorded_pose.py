"""Source-bound sampled 2D pose proposals with interchangeable inference backends."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from fractions import Fraction
from pathlib import Path
from typing import Any, Protocol

from .recorded_camera_intake import MODES
from .recorded_clip_preview import _extract
from .recorded_frame_index import build_frame_index
from .video_alignment import file_sha256

SCHEMA = "motionos.sampled-pose.v1"
JOINTS = (
    "nose", "left_eye_inner", "left_eye", "left_eye_outer", "right_eye_inner",
    "right_eye", "right_eye_outer", "left_ear", "right_ear", "mouth_left",
    "mouth_right", "left_shoulder", "right_shoulder", "left_elbow", "right_elbow",
    "left_wrist", "right_wrist", "left_pinky", "right_pinky", "left_index",
    "right_index", "left_thumb", "right_thumb", "left_hip", "right_hip",
    "left_knee", "right_knee", "left_ankle", "right_ankle", "left_heel",
    "right_heel", "left_foot_index", "right_foot_index",
)
EDGES = (
    (11, 12), (11, 13), (13, 15), (12, 14), (14, 16), (11, 23),
    (12, 24), (23, 24), (23, 25), (25, 27), (24, 26), (26, 28),
    (27, 29), (29, 31), (28, 30), (30, 32),
)
MAX_SAMPLES = 300
MIN_SCORE = 0.5


class PoseBackend(Protocol):
    """Return zero or more poses in canonical JOINTS order, in image coordinates."""

    def metadata(self) -> dict[str, Any]: ...

    def infer(self, image: bytes) -> list[list[dict[str, float | None]]]: ...


def _valid_score(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and 0 <= value <= 1
    )


def normalize_pose(poses: list[list[dict[str, float | None]]]) -> dict[str, Any]:
    """Do not choose between people or invent unavailable joint observations."""
    if len(poses) != 1:
        return {
            "status": "no_pose" if not poses else "multiple_poses",
            "pose_count": len(poses), "joints": {},
        }
    points = poses[0]
    if len(points) != len(JOINTS):
        raise ValueError("backend returned an incompatible landmark layout")
    joints = {}
    for name, point in zip(JOINTS, points, strict=True):
        x, y = point.get("x"), point.get("y")
        visibility, presence = point.get("visibility"), point.get("presence")
        usable = all(_valid_score(v) for v in (x, y, visibility, presence))
        if usable and visibility >= MIN_SCORE and presence >= MIN_SCORE:
            joints[name] = {"x": x, "y": y, "visibility": visibility, "presence": presence}
    return {
        "status": "pose_proposed" if joints else "no_usable_joints",
        "pose_count": 1, "joints": joints,
    }


class MediaPipeBackend:
    """Independent-image inference; no identity continuity or metric depth claims."""

    def __init__(self, model: Path):
        try:
            import mediapipe as mp
        except ImportError as exc:
            raise ValueError("install mediapipe and pillow for local pose inference") from exc
        if not model.is_file() or model.stat().st_size > 128 * 1024**2:
            raise ValueError("expected a local MediaPipe task model under 128 MiB")
        model_bytes = model.read_bytes()
        self._mp = mp
        self._metadata = {
            "name": "mediapipe_pose_landmarker_image",
            "version": mp.__version__,
            "model_sha256": hashlib.sha256(model_bytes).hexdigest(),
            "max_poses": 2,
            "min_pose_detection_confidence": 0.5,
            "min_pose_presence_confidence": 0.5,
        }
        options = mp.tasks.vision.PoseLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_buffer=model_bytes),
            running_mode=mp.tasks.vision.RunningMode.IMAGE,
            num_poses=2,
            min_pose_detection_confidence=0.5,
            min_pose_presence_confidence=0.5,
        )
        self._model = mp.tasks.vision.PoseLandmarker.create_from_options(options)

    def metadata(self) -> dict[str, Any]:
        return dict(self._metadata)

    def infer(self, image: bytes) -> list[list[dict[str, float | None]]]:
        import io

        import numpy as np
        from PIL import Image

        with Image.open(io.BytesIO(image)) as decoded:
            rgb = np.asarray(decoded.convert("RGB")).copy()
        mp_image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
        result = self._model.detect(mp_image)
        return [
            [
                {"x": p.x, "y": p.y, "visibility": p.visibility, "presence": p.presence}
                for p in pose
            ]
            for pose in result.pose_landmarks
        ]

    def close(self) -> None:
        self._model.close()


def analyze_samples(
    rows: list[dict[str, Any]], images: list[bytes], backend: PoseBackend
) -> list[dict[str, Any]]:
    if not 1 <= len(rows) <= MAX_SAMPLES or len(rows) != len(images):
        raise ValueError("invalid pose sample count")
    result = []
    previous = None
    for row, image in zip(rows, images, strict=True):
        pts = row["pts"]
        if type(pts) is not int or (previous is not None and pts <= previous):
            raise ValueError("pose samples require increasing native PTS")
        result.append({
            "frame_index": row["frame_index"], "pts": pts,
            "sample_image_sha256": hashlib.sha256(image).hexdigest(),
            **normalize_pose(backend.infer(image)),
        })
        previous = pts
    return result


def build_pose_report(
    source: str | Path, backend: PoseBackend, *, sample_hz: int = 2,
    flight_mode: str = "unknown",
) -> tuple[dict[str, Any], list[bytes]]:
    if not 1 <= sample_hz <= 10:
        raise ValueError("pose sample rate must be 1 to 10 Hz")
    path = Path(source).resolve(strict=True)
    report = build_frame_index(path, sample_hz=sample_hz, flight_mode=flight_mode)
    index = report["index"]
    selected = index["sample_plan"]["selected_frame_indices"]
    if len(selected) > MAX_SAMPLES:
        raise ValueError("pose sample budget exceeded; use a shorter clip or lower sample rate")
    rows = [index["frames"][i] for i in selected]
    images = _extract(
        path, report["intake"]["video_stream"]["index"], selected,
        [row["pts"] for row in rows], Fraction(index["time_base"]), max_side=960,
    )
    samples = analyze_samples(rows, images, backend)
    digest, size = file_sha256(path)
    if report["source_video"] != {"sha256": digest, "byte_count": size}:
        raise ValueError("source changed during pose inference")
    return {
        "schema_version": SCHEMA,
        "source_video": report["source_video"],
        "time_base": index["time_base"], "first_pts": index["first_pts"],
        "sample_plan": index["sample_plan"], "backend": backend.metadata(),
        "coordinate_frame": "normalized_display_sample_xy_top_left",
        "joint_score_threshold": MIN_SCORE,
        "samples": samples,
        "qualification": report["qualification"],
        "claim_boundary": (
            "Sampled model proposals, not tracked identity, verified anatomy, "
            "continuous motion, metric depth, joint loading or technique scores."
        ),
    }, images


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--sample-hz", type=int, default=2)
    parser.add_argument("--flight-mode", choices=MODES, default="unknown")
    args = parser.parse_args(argv)
    try:
        backend = MediaPipeBackend(args.model)
        try:
            report, _ = build_pose_report(
                args.source, backend, sample_hz=args.sample_hz, flight_mode=args.flight_mode
            )
        finally:
            backend.close()
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(2, f"pose analysis failed: {exc}\n")
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
