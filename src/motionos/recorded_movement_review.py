"""Private one-command visual review of the exact sampled detector images."""

from __future__ import annotations

import argparse
import base64
import hashlib
import html
from fractions import Fraction
from pathlib import Path
from typing import Any

from .recorded_camera_intake import MODES
from .recorded_person_screen import _screen_with_images

LABELS = {
    "single_framed_candidate": "Framed candidate",
    "no_detection": "No detection",
    "multiple_candidates": "Multiple candidates",
    "near_image_edge": "Near image edge",
    "small_candidate": "Small candidate",
    "unsupported_image_size": "Unsupported image size",
}


def _elapsed(pts: int, first: int, tick: Fraction) -> str:
    return f"{float((pts - first) * tick):.2f} s"


def render_review(report: dict[str, Any], images: list[bytes]) -> str:
    """Render internal screening output, verifying exact detector JPEG digests."""
    samples = report["samples"]
    if len(samples) != len(images) or not samples:
        raise ValueError("screened image count mismatch")
    tick = Fraction(report["time_base"])
    first = report["first_pts"]
    tiles = []
    timeline = []
    frame_ids = set()
    for sample, image in zip(samples, images, strict=True):
        if hashlib.sha256(image).hexdigest() != sample["sample_image_sha256"]:
            raise ValueError("screened image digest mismatch")
        frame = int(sample["frame_index"])
        if frame in frame_ids:
            raise ValueError("duplicate screened frame")
        frame_ids.add(frame)
        width, height = (int(v) for v in sample["image_size"])
        if width <= 0 or height <= 0:
            raise ValueError("invalid screened image size")
        status = sample["status"]
        if status not in LABELS:
            raise ValueError("unknown screening status")
        label = LABELS[status]
        category = "good" if status == "single_framed_candidate" else "review"
        timestamp = _elapsed(sample["pts"], first, tick)
        encoded = base64.b64encode(image).decode("ascii")
        rectangles = []
        for box in sample["boxes_xywh"]:
            x, y, w, h = (int(v) for v in box)
            left, top = max(0, x), max(0, y)
            right, bottom = min(width, x + w), min(height, y + h)
            if right > left and bottom > top:
                rectangles.append(
                    f'<rect x="{left}" y="{top}" width="{right-left}" '
                    f'height="{bottom-top}" vector-effect="non-scaling-stroke"/>'
                )
        tiles.append(
            f'<article class="tile {category}" id="frame-{frame}">'
            f'<div class="scene"><img src="data:image/jpeg;base64,{encoded}" '
            f'alt="Source sample at {timestamp}" width="{width}" height="{height}">'
            f'<svg class="overlay" viewBox="0 0 {width} {height}" '
            f'aria-hidden="true">{"".join(rectangles)}</svg></div>'
            f'<div class="meta"><strong>{timestamp}</strong><span>{label}</span>'
            f'<small>Frame {frame} · PTS {int(sample["pts"])}</small></div></article>'
        )
        timeline.append(
            f'<a class="{category}" href="#frame-{frame}" '
            f'aria-label="{timestamp}: {label}" title="{timestamp}: {label}"></a>'
        )
    windows = []
    for window in report["review_windows"]:
        start, end = int(window["start_frame_index"]), int(window["end_frame_index"])
        if start not in frame_ids or end not in frame_ids:
            raise ValueError("review window refers to missing sample")
        begin = _elapsed(window["start_pts"], first, tick)
        finish = _elapsed(window["end_pts"], first, tick)
        windows.append(
            f'<a class="window" href="#frame-{start}"><strong>{begin} to {finish}</strong>'
            f'<span>{int(window["sample_count"])} sampled candidates</span></a>'
        )
    total = len(samples)
    framed = sum(s["status"] == "single_framed_candidate" for s in samples)
    digest = html.escape(report["source_video"]["sha256"])
    window_content = "".join(windows) or "<p>No candidate windows found. Review samples below.</p>"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';
 img-src data:; style-src 'unsafe-inline'">
<title>MotionOS | Movement review</title>
<style>
*{{box-sizing:border-box}}html{{scroll-behavior:smooth}}body{{margin:0 auto;
max-width:1280px;padding:clamp(16px,4vw,48px);background:#101820;color:#edf3f6;
font:15px system-ui,sans-serif}}h1{{font-size:clamp(26px,4vw,44px);margin:8px 0}}
h2{{font-size:19px;margin:28px 0 12px}}p,small{{color:#b6c5cf;line-height:1.6}}
.eyebrow{{color:#9dd6bc;font-size:12px;letter-spacing:.12em;font-weight:700}}
.stats{{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:20px 0}}
.stat,.window,.tile{{background:#1c2934;border:1px solid #34434e;border-radius:12px}}
.stat{{padding:14px}}.stat b{{display:block;font-size:28px}}.stat span{{font-size:12px}}
.timeline{{display:flex;flex-wrap:wrap;gap:4px;margin:12px 0}}
.timeline a{{width:14px;height:24px;border-radius:3px;background:#bd9057}}
.timeline a.good{{background:#65c8a1}}a:focus-visible,input:focus-visible{{outline:3px solid white}}
.windows{{display:flex;flex-wrap:wrap;gap:10px}}.window{{padding:12px;color:inherit;
text-decoration:none;display:flex;flex-direction:column;gap:4px}}.window span{{font-size:12px;
color:#b6c5cf}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(260px,100%),
1fr));gap:12px;margin-top:14px}}.tile{{overflow:hidden;scroll-margin-top:16px}}
.tile:target{{outline:3px solid #9dd6bc}}.scene{{position:relative;background:#0b1116}}
.scene img{{display:block;width:100%;height:auto}}.overlay{{position:absolute;inset:0;
width:100%;height:100%;fill:none;stroke:#efb46c;stroke-width:2;pointer-events:none}}
.good .overlay{{stroke:#65c8a1}}.meta{{padding:12px;display:flex;flex-wrap:wrap;
justify-content:space-between;gap:5px}}.meta small{{width:100%}}.meta span{{font-size:12px}}
.controls{{padding:12px 0}}label{{display:inline-block;margin:8px 12px 8px 2px}}
#hide-boxes:checked ~ .grid .overlay{{display:none}}
#framed:checked ~ .grid .review,#needs-review:checked ~ .grid .good{{display:none}}
#framed:checked ~ .grid .tile:target,#needs-review:checked ~ .grid .tile:target{{display:block}}
code{{overflow-wrap:anywhere}}@media(max-width:480px){{.stat{{padding:8px}}.stat b{{font-size:22px}}}}
</style></head><body>
<div class="eyebrow">MOTIONOS / LOCAL REVIEW</div><h1>Movement explorer</h1>
<p>Inspect what the detector saw, then decide which footage deserves deeper analysis.</p>
<div class="stats"><div class="stat"><b>{total}</b><span>Sampled frames</span></div>
<div class="stat"><b>{framed}</b><span>Framed candidates</span></div>
<div class="stat"><b>{len(windows)}</b><span>Review windows</span></div></div>
<h2>Sample timeline</h2><p>Each tile is one observed sample, in native timestamp order.
Green means a framed candidate; amber means review. Spacing is not proportional to time.</p>
<div class="timeline">{"".join(timeline)}</div>
<h2>Candidate review windows</h2><div class="windows">{window_content}</div>
<h2>Source frames</h2><div class="controls">
<input type="checkbox" id="hide-boxes"><label for="hide-boxes">Hide detector boxes</label>
<input type="radio" id="all" name="filter" checked><label for="all">All samples</label>
<input type="radio" id="framed" name="filter"><label for="framed">Framed</label>
<input type="radio" id="needs-review" name="filter"><label for="needs-review">Needs review</label>
<div class="grid">{"".join(tiles)}</div></div>
<p>Sampled detector proposals only, not continuous tracking, confirmed attempts,
pose measurements or evidence of technique. A missed detection does not prove absence.
Native timestamps are relative to the first decoded frame, not a browser seek mapping.</p>
<p>Private local report. Contains identifiable source imagery; do not publish without consent.</p>
<p>Source SHA-256: <code>{digest}</code></p></body></html>"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--flight-mode", choices=MODES, default="unknown")
    args = parser.parse_args(argv)
    try:
        if args.output.suffix.lower() != ".html" or args.output.exists():
            raise ValueError("output must be a new .html file")
        report, images = _screen_with_images(args.source, flight_mode=args.flight_mode)
        document = render_review(report, images)
        with args.output.open("x", encoding="utf-8") as handle:
            handle.write(document)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"movement review failed: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
