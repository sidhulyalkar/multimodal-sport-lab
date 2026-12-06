import hashlib
import shutil
import subprocess

import pytest

from motionos.recorded_pose import JOINTS, analyze_samples, build_pose_report, normalize_pose
from motionos.recorded_pose_review import render_pose_review


def points():
    return [
        {"x": 0.3, "y": 0.4, "visibility": 0.9, "presence": 0.8}
        for _ in JOINTS
    ]


class FixtureBackend:
    def metadata(self):
        return {"name": "synthetic_fixture", "version": "1"}

    def infer(self, image):
        return [points()]


@pytest.mark.parametrize(("poses", "status"), [
    ([], "no_pose"),
    ([points(), points()], "multiple_poses"),
    ([points()], "pose_proposed"),
])
def test_pose_count_gate(poses, status):
    result = normalize_pose(poses)
    assert result["status"] == status
    assert len(result["joints"]) == (len(JOINTS) if status == "pose_proposed" else 0)


def test_missing_and_invalid_landmarks_are_omitted():
    pose = points()
    pose[11]["visibility"] = 0.1
    pose[12]["x"] = float("nan")
    pose[13]["presence"] = None
    pose[14]["y"] = 1.1
    result = normalize_pose([pose])
    assert set(JOINTS[11:15]).isdisjoint(result["joints"])
    assert len(result["joints"]) == len(JOINTS) - 4


def test_wrong_layout_rejected():
    with pytest.raises(ValueError, match="layout"):
        normalize_pose([[points()[0]]])


def test_timestamp_and_image_identity():
    rows = [{"pts": 7, "frame_index": 2}, {"pts": 9, "frame_index": 3}]
    images = [b"first", b"second"]
    samples = analyze_samples(rows, images, FixtureBackend())
    assert samples[0]["pts"] == 7
    assert samples[1]["sample_image_sha256"] == hashlib.sha256(images[1]).hexdigest()
    with pytest.raises(ValueError, match="increasing"):
        analyze_samples(rows[::-1], images, FixtureBackend())


def test_overlay_requires_accepted_endpoints_and_exact_image():
    image = b"fixture"
    sample = analyze_samples([{"pts": 7, "frame_index": 2}], [image], FixtureBackend())[0]
    sample["joints"] = {name: sample["joints"][name] for name in JOINTS[11:13]}
    report = {
        "samples": [sample], "time_base": "1/10", "first_pts": 0,
        "source_video": {"sha256": "a" * 64}, "backend": FixtureBackend().metadata(),
    }
    document = render_pose_review(report, [image])
    assert document.count("<line ") == 1
    assert "0.70 s" in document
    assert "2/33 accepted landmarks" in document
    assert "synthetic_fixture" in document
    with pytest.raises(ValueError, match="digest"):
        render_pose_review(report, [b"wrong"])
    sample["status"] = "multiple_poses"
    assert "<line " not in render_pose_review(report, [image])


@pytest.mark.skipif(
    not shutil.which("ffmpeg") or not shutil.which("ffprobe"),
    reason="requires FFmpeg",
)
def test_generated_video_pose_pipeline_with_fixture_backend(tmp_path):
    source = tmp_path / "fixture.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi",
         "-i", "testsrc2=size=160x120:rate=10", "-t", "2",
         "-c:v", "mpeg4", str(source)],
        check=True, timeout=30,
    )
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    report, images = build_pose_report(source, FixtureBackend(), sample_hz=2)
    assert len(images) == len(report["samples"]) == 4
    assert report["source_video"]["sha256"] == before
    assert hashlib.sha256(source.read_bytes()).hexdigest() == before
    assert not report["qualification"]["metric_geometry_qualified"]
    assert render_pose_review(report, images).count("data:image/jpeg;base64,") == 4
