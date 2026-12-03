import hashlib

import pytest

from motionos import recorded_camera_intake as intake


@pytest.fixture
def movie(tmp_path):
    source = tmp_path / "source.MP4"
    source.write_bytes(b"synthetic media bytes")
    return source


@pytest.fixture
def metadata(monkeypatch):
    data = {
        "streams": [{
            "index": 0, "width": 3840, "height": 2160,
            "time_base": "1/90000", "avg_frame_rate": "60000/1001",
            "r_frame_rate": "60/1", "start_pts": 9000,
            "side_data_list": [{"rotation": -90}],
        }],
        "format": {"duration": "10.012"},
    }
    monkeypatch.setattr(intake, "_probe", lambda path: data)
    return data


def test_receipt_preserves_native_metadata_and_refuses_qualification(movie, metadata):
    receipt = intake.build_recorded_camera_receipt(movie, flight_mode="hover")
    assert receipt["source_video"]["sha256"] == hashlib.sha256(movie.read_bytes()).hexdigest()
    assert receipt["source_video"]["byte_count"] == movie.stat().st_size
    assert receipt["video_stream"]["time_base"] == "1/90000"
    assert receipt["video_stream"]["avg_frame_rate"] == "60000/1001"
    assert receipt["video_stream"]["start_pts"] == 9000
    assert receipt["rotation_metadata"]["display_matrix_degrees"] == [-90]
    assert receipt["camera_motion"] == "unknown_or_moving"
    assert not any(receipt["qualification"].values())
    assert receipt["declared_flight_mode"] == "hover"


def test_missing_optional_metadata_stays_missing(movie, metadata):
    del metadata["streams"][0]["time_base"]
    del metadata["streams"][0]["avg_frame_rate"]
    receipt = intake.build_recorded_camera_receipt(movie)
    assert receipt["video_stream"]["time_base"] is None
    assert receipt["video_stream"]["avg_frame_rate"] is None


@pytest.mark.parametrize("streams", [[], [None], [{"index": 0, "width": 0, "height": 1}]])
def test_invalid_video_stream_rejected(movie, metadata, streams):
    metadata["streams"] = streams
    with pytest.raises(ValueError):
        intake.build_recorded_camera_receipt(movie)


def test_mutating_source_rejected(movie, metadata, monkeypatch):
    def mutate(path):
        path.write_bytes(b"changed source")
        return metadata

    monkeypatch.setattr(intake, "_probe", mutate)
    with pytest.raises(ValueError, match="source changed"):
        intake.build_recorded_camera_receipt(movie)


def test_reject_nonvideo_and_empty(tmp_path):
    source = tmp_path / "source.txt"
    source.write_bytes(b"test")
    with pytest.raises(ValueError):
        intake.build_recorded_camera_receipt(source)
    empty = tmp_path / "empty.mp4"
    empty.touch()
    with pytest.raises(ValueError, match="empty"):
        intake.build_recorded_camera_receipt(empty)


def test_invalid_mode_rejected(movie):
    with pytest.raises(ValueError, match="flight mode"):
        intake.build_recorded_camera_receipt(movie, flight_mode="invented")


def test_cli_json(movie, metadata, capsys):
    assert intake.main([str(movie)]) == 0
    assert intake.SCHEMA_VERSION in capsys.readouterr().out
