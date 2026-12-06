"""Local visual inspection of sampled, source-bound 2D pose proposals."""

from __future__ import annotations

import argparse
import base64
import hashlib
import html
from fractions import Fraction
from pathlib import Path
from typing import Any

from .recorded_camera_intake import MODES
from .recorded_pose import EDGES, JOINTS, MediaPipeBackend, build_pose_report


def _overlay(joints: dict[str, Any]) -> str:
    lines = []
    for a, b in EDGES:
        if JOINTS[a] not in joints or JOINTS[b] not in joints:
            continue
        p, q = joints[JOINTS[a]], joints[JOINTS[b]]
        lines.append(
            f'<line x1="{p["x"]:.6f}" y1="{p["y"]:.6f}" '
            f'x2="{q["x"]:.6f}" y2="{q["y"]:.6f}" '
            'vector-effect="non-scaling-stroke"/>'
        )
    return "".join(lines)


def render_pose_review(report: dict[str, Any], images: list[bytes]) -> str:
    samples = report["samples"]
    if not samples or len(samples) != len(images):
        raise ValueError("pose sample image count mismatch")
    tick = Fraction(report["time_base"])
    first = report["first_pts"]
    tiles = []
    valid = 0
    for sample, image in zip(samples, images, strict=True):
        if hashlib.sha256(image).hexdigest() != sample["sample_image_sha256"]:
            raise ValueError("pose sample image digest mismatch")
        status = sample["status"]
        joints = sample["joints"] if status == "pose_proposed" else {}
        valid += bool(joints)
        elapsed = float((sample["pts"] - first) * tick)
        encoded = base64.b64encode(image).decode("ascii")
        status_label = html.escape(status.replace("_", " "))
        tiles.append(
            '<article><div class="scene">'
            f'<img loading="lazy" src="data:image/jpeg;base64,{encoded}" '
            f'alt="Source sample at {elapsed:.2f} seconds">'
            '<svg class="pose" viewBox="0 0 1 1" preserveAspectRatio="none" '
            f'aria-hidden="true">{_overlay(joints)}</svg></div>'
            f'<div class="meta"><b>{elapsed:.2f} s</b> · {status_label}'
            f'<small>Frame {int(sample["frame_index"])} · PTS {int(sample["pts"])}'
            f' · {len(joints)}/{len(JOINTS)} accepted landmarks</small></div></article>'
        )
    source = html.escape(report["source_video"]["sha256"])
    backend = html.escape(str(report["backend"]["name"]))
    version = html.escape(str(report["backend"].get("version", "unknown")))
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';
 img-src data:; style-src 'unsafe-inline'">
<title>MotionOS | Pose explorer</title>
<style>
*{{box-sizing:border-box}}body{{margin:auto;max-width:1200px;padding:24px;
background:#101820;color:#edf3f6;font:15px system-ui,sans-serif}}
h1{{font-size:clamp(24px,4vw,40px)}}p,small{{color:#b6c5cf;line-height:1.5}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(280px,100%),1fr));
gap:14px;margin:18px 0}}article{{background:#1c2934;border-radius:12px;overflow:hidden}}
.scene{{position:relative}}img{{display:block;width:100%;height:auto}}
.pose{{position:absolute;inset:0;width:100%;height:100%;fill:none;
stroke:#78e5bc;stroke-width:2.5;stroke-linecap:round;pointer-events:none}}
.meta{{padding:12px}}small{{display:block;margin-top:6px}}
#hide:checked ~ .grid .pose{{display:none}}code{{overflow-wrap:anywhere}}
</style></head><body>
<h1>MotionOS · Pose explorer</h1>
<p>{valid} of {len(samples)} sampled images have accepted landmark proposals.
Backend: {backend} ({version}).</p>
<p>Lines connect only accepted joint endpoints in each exact source image.
Uncertain and missing points are omitted. No pose is carried across frames.</p>
<input type="checkbox" id="hide"><label for="hide">Hide pose overlay</label>
<div class="grid">{"".join(tiles)}</div>
<p>Sampled 2D model proposals only. Not continuous tracking, metric 3D,
identity verification, muscle activation or technique scoring.</p>
<p>Private local report containing identifiable images. Source SHA-256:
<code>{source}</code></p></body></html>"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--sample-hz", type=int, default=2)
    parser.add_argument("--flight-mode", choices=MODES, default="unknown")
    args = parser.parse_args(argv)
    try:
        if args.output.suffix.lower() != ".html" or args.output.exists():
            raise ValueError("output must be a new .html file")
        backend = MediaPipeBackend(args.model)
        try:
            report, images = build_pose_report(
                args.source, backend, sample_hz=args.sample_hz, flight_mode=args.flight_mode
            )
        finally:
            backend.close()
        document = render_pose_review(report, images)
        with args.output.open("x", encoding="utf-8") as handle:
            handle.write(document)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(2, f"pose review failed: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
