import hashlib
import shutil
import subprocess

import pytest

from motionos.recorded_frame_index import build_frame_index, index_frames


def frames(*pts):
    return [{"pts": p, "best_effort_timestamp": p, "key_frame": int(i == 0)}
            for i, p in enumerate(pts)]


def test_constant_rate_sampling_with_nonzero_pts():
    index = index_frames(frames(*range(100, 201, 10)), "1/100", sample_hz=5)
    assert index["first_pts"] == 100
    assert index["frame_count"] == 11
    assert index["sample_plan"]["selected_frame_indices"] == [0, 2, 4, 6, 8, 10]
    assert index["distinct_pts_step_count"] == 1


def test_variable_rate_and_gap_no_invented_frames():
    index = index_frames(frames(0, 20, 40, 100), "1/100", sample_hz=5)
    assert index["sample_plan"]["selected_frame_indices"] == [0, 1, 2, 3]
    assert index["sample_plan"]["missed_target_count"] == 2
    assert index["max_pts_gap_s"] == 0.6
    assert index["distinct_pts_step_count"] == 2


@pytest.mark.parametrize("rows", [frames(0, 0), frames(2, 1), [{"key_frame": 1}], []])
def test_reject_bad_pts(rows):
    with pytest.raises(ValueError):
        index_frames(rows, "1/100")


@pytest.mark.parametrize("time_base", ["0/1", "1/0", "bad", "-1/10"])
def test_reject_bad_time_base(time_base):
    with pytest.raises(ValueError):
        index_frames(frames(0, 1), time_base)


def test_sample_rate_bounds():
    with pytest.raises(ValueError):
        index_frames(frames(0, 1), "1/100", sample_hz=31)


def test_negative_initial_pts():
    index = index_frames(frames(-10, 0, 10), "1/10", sample_hz=1)
    assert index["first_pts"] == -10
    assert index["sample_plan"]["selected_frame_indices"] == [0, 1, 2]


@pytest.mark.skipif(
    not shutil.which("ffmpeg") or not shutil.which("ffprobe"),
    reason="requires FFmpeg and ffprobe",
)
def test_real_mp4_round_trip(tmp_path):
    movie = tmp_path / "generated.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi",
         "-i", "testsrc2=size=160x120:rate=12", "-t", "2",
         "-c:v", "mpeg4", str(movie)],
        check=True, timeout=30,
    )
    original = hashlib.sha256(movie.read_bytes()).hexdigest()
    report = build_frame_index(movie, sample_hz=4, flight_mode="hover")
    assert report["source_video"]["sha256"] == original
    assert hashlib.sha256(movie.read_bytes()).hexdigest() == original
    assert report["index"]["frame_count"] == 24
    assert report["index"]["sample_plan"]["selected_frame_indices"] == list(range(0, 24, 3))
    assert report["qualification"]["frame_pts_indexed"]
    assert not report["qualification"]["camera_calibrated"]
    assert not report["qualification"]["watch_aligned"]
    assert not report["qualification"]["training_ready"]
