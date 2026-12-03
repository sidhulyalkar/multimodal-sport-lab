import hashlib
import shutil
import subprocess

import pytest

from motionos.recorded_clip_preview import _select_indices, build_clip_preview, main


def test_preview_index_budget_and_endpoints():
    selected = _select_indices(list(range(500)))
    assert len(selected) == 12
    assert selected[0] == 0
    assert selected[-1] == 499
    assert selected == sorted(set(selected))
    assert _select_indices([0, 2, 5]) == [0, 2, 5]


@pytest.mark.skipif(
    not shutil.which("ffmpeg") or not shutil.which("ffprobe"),
    reason="requires FFmpeg and ffprobe",
)
def test_real_preview(tmp_path):
    movie = tmp_path / "generated.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi",
         "-i", "testsrc2=size=160x120:rate=12", "-t", "2",
         "-c:v", "mpeg4", str(movie)],
        check=True, timeout=30,
    )
    digest = hashlib.sha256(movie.read_bytes()).hexdigest()
    html = build_clip_preview(movie)
    assert html.count("data:image/jpeg;base64,") == 10
    assert "24 decoded frames" in html
    assert digest in html
    assert "not detected attempts" in html
    assert hashlib.sha256(movie.read_bytes()).hexdigest() == digest
    assert str(movie) not in html


def test_output_never_overwritten(tmp_path):
    target = tmp_path / "preview.html"
    target.write_text("existing")
    with pytest.raises(SystemExit) as exc:
        main(["missing.mp4", "--output", str(target)])
    assert exc.value.code == 2
    assert target.read_text() == "existing"
