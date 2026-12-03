"""Offline sampled person-detection baseline; not identity tracking or pose analysis."""

from __future__ import annotations

import argparse
import hashlib
import json
from fractions import Fraction
from pathlib import Path
from typing import Any

from .recorded_camera_intake import MODES
from .recorded_clip_preview import _extract
from .recorded_frame_index import build_frame_index
from .video_alignment import file_sha256

SCHEMA_VERSION = "motionos.person-screen.v1"
MAX_SAMPLES = 120
MAX_SIDE = 960


def classify_boxes(
    boxes: list[list[int]], width: int, height: int
) -> dict[str, Any]:
    """Conservative image-space framing heuristic, not an occlusion measurement."""
    if width <= 0 or height <= 0:
        raise ValueError("invalid image dimensions")
    if any(
        len(box) != 4 or box[2] <= 0 or box[3] <= 0
        for box in boxes
    ):
        raise ValueError("invalid detector box")
    status = "no_detection"
    if len(boxes) > 1:
        status = "multiple_candidates"
    elif len(boxes) == 1:
        x, y, w, h = boxes[0]
        margin = 0.02
        if (
            x < width * margin or y < height * margin
            or x + w > width * (1 - margin) or y + h > height * (1 - margin)
        ):
            status = "near_image_edge"
        elif h < max(128, height * 0.22):
            status = "small_candidate"
        else:
            status = "single_framed_candidate"
    return {"status": status, "boxes_xywh": boxes, "image_size": [width, height]}


def candidate_windows(
    samples: list[dict[str, Any]], tick: Fraction
) -> list[dict[str, Any]]:
    """Group consecutive framed detections; never bridge gaps or rejected frames."""
    if tick <= 0:
        raise ValueError("invalid time base")
    windows: list[dict[str, Any]] = []
    run: list[dict[str, Any]] = []

    def flush() -> None:
        if len(run) >= 3:
            windows.append({
                "start_pts": run[0]["pts"],
                "end_pts": run[-1]["pts"],
                "start_frame_index": run[0]["frame_index"],
                "end_frame_index": run[-1]["frame_index"],
                "sample_count": len(run),
                "observed_span_s": float((run[-1]["pts"] - run[0]["pts"]) * tick),
                "label": "candidate_review_window",
            })
        run.clear()

    previous = None
    for sample in samples:
        pts = sample["pts"]
        if previous is not None and pts <= previous:
            raise ValueError("sample PTS must increase")
        if previous is not None and (pts - previous) * tick > Fraction(3, 2):
            flush()
        if sample["status"] == "single_framed_candidate":
            run.append(sample)
        else:
            flush()
        previous = pts
    flush()
    return windows


def _screen_with_images(
    source: str | Path, *, flight_mode: str = "unknown"
) -> tuple[dict[str, Any], list[bytes]]:
    try:
        import cv2
        import numpy as np
    except ImportError as exc:
        raise ValueError("install opencv-python-headless to enable person screening") from exc
    path = Path(source).resolve(strict=True)
    report = build_frame_index(path, flight_mode=flight_mode, sample_hz=1)
    index = report["index"]
    indices = index["sample_plan"]["selected_frame_indices"][:MAX_SAMPLES]
    pts = [index["frames"][i]["pts"] for i in indices]
    tick = Fraction(index["time_base"])
    images = _extract(
        path, report["intake"]["video_stream"]["index"], indices, pts, tick,
        max_side=MAX_SIDE,
    )
    detector = cv2.HOGDescriptor()
    detector.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())
    samples = []
    for i, timestamp, image in zip(indices, pts, images, strict=True):
        frame = cv2.imdecode(np.frombuffer(image, dtype=np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            raise ValueError("verified thumbnail could not be decoded")
        height, width = frame.shape[:2]
        # The default HOG window is 64 x 128. Avoid calling it on smaller images.
        boxes = []
        weights = []
        if width >= 64 and height >= 128:
            detected, raw_weights = detector.detectMultiScale(
                frame, hitThreshold=0.5, winStride=(8, 8), padding=(8, 8), scale=1.05,
            )
            boxes = [[int(v) for v in box] for box in detected]
            weights = [float(v) for v in np.asarray(raw_weights).reshape(-1)]
        sample = classify_boxes(boxes, width, height)
        if width < 64 or height < 128:
            sample["status"] = "unsupported_image_size"
        samples.append({
            "frame_index": i,
            "pts": timestamp,
            **sample,
            "detector_margin": weights,
            "sample_image_sha256": hashlib.sha256(image).hexdigest(),
        })
    digest, size = file_sha256(path)
    if digest != report["source_video"]["sha256"] or size != report["source_video"]["byte_count"]:
        raise ValueError("source changed during screening")
    statuses = {sample["status"] for sample in samples}
    counts = {status: sum(s["status"] == status for s in samples) for status in sorted(statuses)}
    return {
        "schema_version": SCHEMA_VERSION,
        "source_video": report["source_video"],
        "time_base": str(tick),
        "first_pts": index["first_pts"],
        "detector": {
            "name": "opencv_default_hog_people_svm",
            "opencv_version": cv2.__version__,
            "hit_threshold": 0.5,
            "max_image_side": MAX_SIDE,
            "target_sample_hz": 1,
            "max_samples": MAX_SAMPLES,
        },
        "sample_plan": index["sample_plan"],
        "sample_count": len(samples),
        "status_counts": counts,
        "samples": samples,
        "review_windows": candidate_windows(samples, tick),
        "qualification": report["qualification"],
        "claim_boundary": (
            "Detector proposals only; no person identity, continuous visibility, "
            "occlusion, activity labels, pose, or biomechanics qualification. "
            "Detector margins are not calibrated probabilities."
        ),
    }, images


def build_person_screen(source: str | Path, *, flight_mode: str = "unknown") -> dict[str, Any]:
    report, _ = _screen_with_images(source, flight_mode=flight_mode)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--flight-mode", choices=MODES, default="unknown")
    args = parser.parse_args(argv)
    try:
        report = build_person_screen(args.source, flight_mode=args.flight_mode)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"person screening failed: {exc}\n")
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
