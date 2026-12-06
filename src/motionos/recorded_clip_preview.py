"""Generate a private, timestamp-verified visual contact sheet for a recorded clip."""

from __future__ import annotations

import argparse
import base64
import re
import subprocess
import tempfile
from fractions import Fraction
from pathlib import Path

from .recorded_camera_intake import MODES
from .recorded_frame_index import build_frame_index
from .video_alignment import file_sha256

MAX_THUMBNAILS = 12


def _select_indices(indices: list[int]) -> list[int]:
    if len(indices) <= MAX_THUMBNAILS:
        return indices
    return [
        indices[i * (len(indices) - 1) // (MAX_THUMBNAILS - 1)]
        for i in range(MAX_THUMBNAILS)
    ]


def _extract(
    source: Path, stream_index: int, indices: list[int], expected: list[int],
    time_base: Fraction, *, max_side: int = 320,
) -> list[bytes]:
    if not 64 <= max_side <= 960:
        raise ValueError("unsupported thumbnail resolution")
    expression = "+".join(f"eq(n\\,{i})" for i in indices)
    filters = (
        f"select={expression},showinfo,"
        f"scale={max_side}:{max_side}:force_original_aspect_ratio=decrease"
    )
    with tempfile.TemporaryDirectory(prefix="motionos-preview-") as folder:
        target = Path(folder) / "frame-%03d.jpg"
        try:
            result = subprocess.run(
                [
                    "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "info",
                    "-xerror", "-protocol_whitelist", "file", "-copyts",
                    "-i", str(source), "-map", f"0:{stream_index}", "-an", "-sn", "-dn",
                    "-vf", filters, "-fps_mode", "passthrough", "-q:v", "3", str(target),
                ],
                capture_output=True, text=True, check=True, timeout=180,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise ValueError("thumbnail decoding failed") from exc
        lines = [line for line in result.stderr.splitlines() if "Parsed_showinfo_" in line]
        config = [
            match.group(1) for line in lines
            if (match := re.search(r"config in time_base: (\d+/\d+)", line))
        ]
        actual = [
            int(match.group(1)) for line in lines
            if (match := re.search(r"\bn:\s*\d+\s+pts:\s*(-?\d+)", line))
        ]
        if (
            len(config) != 1
            or Fraction(config[0]) != time_base
            or actual != expected
        ):
            raise ValueError("thumbnail frame identity could not be verified")
        paths = sorted(Path(folder).glob("frame-*.jpg"))
        if len(paths) != len(indices):
            raise ValueError("thumbnail count differs from verified frame count")
        return [path.read_bytes() for path in paths]


def build_clip_preview(source: str | Path, *, flight_mode: str = "unknown") -> str:
    path = Path(source).resolve(strict=True)
    report = build_frame_index(path, flight_mode=flight_mode)
    index = report["index"]
    indices = _select_indices(index["sample_plan"]["selected_frame_indices"])
    pts = [index["frames"][i]["pts"] for i in indices]
    tick = Fraction(index["time_base"])
    images = _extract(path, report["intake"]["video_stream"]["index"], indices, pts, tick)
    digest, size = file_sha256(path)
    if digest != report["source_video"]["sha256"] or size != report["source_video"]["byte_count"]:
        raise ValueError("source changed during preview generation")
    tiles = []
    for i, timestamp, image in zip(indices, pts, images, strict=True):
        elapsed = float((timestamp - index["first_pts"]) * tick)
        encoded = base64.b64encode(image).decode("ascii")
        tiles.append(
            f'<figure><img src="data:image/jpeg;base64,{encoded}" '
            f'alt="Decoded video frame {i}">'
            f'<figcaption>{elapsed:.3f} s · frame {i} · PTS {timestamp}</figcaption></figure>'
        )
    span = index["observed_frame_span_s"]
    count = index["frame_count"]
    gap = index["max_pts_gap_s"]
    gap_label = "Unavailable" if gap is None else f"{gap:.4f} s"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';
  img-src data:; style-src 'unsafe-inline'">
<title>MotionOS · Clip preview</title>
<style>
* {{box-sizing:border-box}} body {{font:16px system-ui,sans-serif;background:#10171e;
color:#ecf0f3;max-width:1100px;margin:auto;padding:28px}}
h1 {{font-size:1.8rem}} p {{color:#bac8d2;line-height:1.5}} .grid {{display:grid;
grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px}}
figure {{margin:0;background:#1c2934;border-radius:10px;overflow:hidden}}
img {{display:block;width:100%;height:210px;object-fit:contain;background:#0b1116}}
figcaption {{padding:12px;font-size:.84rem}} code {{overflow-wrap:anywhere}}
</style></head><body>
<h1>Movement clip · First look</h1>
<p>{count} decoded frames · {span:.3f} s observed span · Largest PTS gap: {gap_label}</p>
<p>Review full-body visibility, framing and lighting. These are sampled source images,
not detected attempts, reconstructed pose, a score, or calibrated measurements.</p>
<div class="grid">{''.join(tiles)}</div>
<p>Private local preview. Contains identifiable imagery. Do not publish without consent.</p>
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
        html = build_clip_preview(args.source, flight_mode=args.flight_mode)
        with args.output.open("x", encoding="utf-8") as handle:
            handle.write(html)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"preview failed: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
