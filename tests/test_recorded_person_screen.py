import importlib.util
import shutil
import subprocess
from fractions import Fraction

import pytest

from motionos.recorded_person_screen import build_person_screen, candidate_windows, classify_boxes


@pytest.mark.parametrize(("boxes", "status"), [
    ([], "no_detection"),
    ([[100, 100, 80, 200], [300, 100, 80, 200]], "multiple_candidates"),
    ([[0, 100, 80, 200]], "near_image_edge"),
    ([[100, 100, 40, 80]], "small_candidate"),
    ([[100, 100, 80, 200]], "single_framed_candidate"),
])
def test_framing_categories(boxes, status):
    assert classify_boxes(boxes, 640, 480)["status"] == status


def sample(pts, status="single_framed_candidate"):
    return {"pts": pts, "frame_index": pts, "status": status}


def test_candidate_windows_do_not_bridge_rejections_or_gaps():
    samples = [
        sample(0), sample(1), sample(2),
        sample(3, "multiple_candidates"),
        sample(4), sample(5),
        sample(8), sample(9), sample(10),
    ]
    windows = candidate_windows(samples, Fraction(1))
    assert [(w["start_pts"], w["end_pts"]) for w in windows] == [(0, 2), (8, 10)]
    assert all(w["sample_count"] == 3 for w in windows)


def test_nonmonotonic_samples_rejected():
    with pytest.raises(ValueError, match="increase"):
        candidate_windows([sample(2), sample(1)], Fraction(1))


def test_invalid_box_rejected():
    with pytest.raises(ValueError, match="box"):
        classify_boxes([[10, 10, 0, 5]], 640, 480)


@pytest.mark.skipif(
    not shutil.which("ffmpeg")
    or not shutil.which("ffprobe")
    or importlib.util.find_spec("cv2") is None,
    reason="requires optional OpenCV and FFmpeg",
)
def test_empty_scene_has_no_review_windows(tmp_path):
    source = tmp_path / "empty-scene.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi",
         "-i", "color=c=black:s=320x240:r=10", "-t", "3",
         "-c:v", "mpeg4", str(source)],
        check=True, timeout=30,
    )
    report = build_person_screen(source)
    assert report["sample_count"] == 3
    assert report["status_counts"] == {"no_detection": 3}
    assert not report["review_windows"]
    assert not report["qualification"]["metric_geometry_qualified"]
