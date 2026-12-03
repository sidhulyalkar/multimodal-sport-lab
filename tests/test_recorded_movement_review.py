import hashlib
import importlib.util
import shutil
import subprocess

import pytest

from motionos.recorded_movement_review import main, render_review


def fixture_report():
    images = [b"test fixture one", b"test fixture two", b"test fixture three"]
    samples = [
        {
            "frame_index": i * 10,
            "pts": 100 + i * 10,
            "image_size": [640, 480],
            "status": "single_framed_candidate",
            "boxes_xywh": [[100, 50, 80, 200]],
            "sample_image_sha256": hashlib.sha256(image).hexdigest(),
        }
        for i, image in enumerate(images)
    ]
    report = {
        "samples": samples,
        "first_pts": 100,
        "time_base": "1/10",
        "source_video": {"sha256": "a" * 64},
        "review_windows": [{
            "start_frame_index": 0, "end_frame_index": 20,
            "start_pts": 100, "end_pts": 120, "sample_count": 3,
        }],
    }
    return report, images


def test_review_contains_source_local_overlays_and_controls():
    report, images = fixture_report()
    document = render_review(report, images)
    assert document.count("data:image/jpeg;base64,") == 3
    assert 'viewBox="0 0 640 480"' in document
    assert 'x="100" y="50" width="80" height="200"' in document
    assert 'href="#frame-20"' in document
    assert "0.00 s to 2.00 s" in document
    assert 'id="hide-boxes"' in document
    assert 'id="needs-review"' in document
    assert "not continuous tracking" in document
    assert "<script" not in document


def test_review_refuses_wrong_image():
    report, images = fixture_report()
    images[0] = b"changed image"
    with pytest.raises(ValueError, match="digest mismatch"):
        render_review(report, images)


def test_review_refuses_missing_window_reference():
    report, images = fixture_report()
    report["review_windows"][0]["end_frame_index"] = 99
    with pytest.raises(ValueError, match="missing sample"):
        render_review(report, images)


def test_review_does_not_overwrite_existing_output(tmp_path):
    output = tmp_path / "review.html"
    output.write_text("existing")
    with pytest.raises(SystemExit):
        main(["missing.mp4", "--output", str(output)])
    assert output.read_text() == "existing"


@pytest.mark.skipif(
    not shutil.which("ffmpeg") or not shutil.which("ffprobe")
    or importlib.util.find_spec("cv2") is None,
    reason="requires optional OpenCV and FFmpeg",
)
def test_generated_video_to_private_html(tmp_path):
    source = tmp_path / "empty-scene.mp4"
    output = tmp_path / "review.html"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi",
         "-i", "color=c=black:s=320x240:r=10", "-t", "3",
         "-c:v", "mpeg4", str(source)],
        check=True, timeout=30,
    )
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    assert main([str(source), "--output", str(output)]) == 0
    document = output.read_text()
    assert document.count("data:image/jpeg;base64,") == 3
    assert "No candidate windows found" in document
    assert "<rect " not in document
    assert digest in document
    assert str(source) not in document
    assert hashlib.sha256(source.read_bytes()).hexdigest() == digest
