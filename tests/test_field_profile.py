import json
import subprocess
import sys

import pytest

from motionos.field_profile import BOUTS, GNSS, HR, IMU, VIDEO, field_profile
from motionos.schema import DeviceDescriptor, SensorEvent, SessionManifest
from motionos.session import SessionWriter


def fixture(
    root,
    day=1,
    sport="trail_run",
    athlete="local",
    speed=2,
    bad_clock=False,
    generator=False,
    **changes,
):
    spec = {
        "session_id": f"trial-{day}",
        "protocol": "repeat",
        "equipment": "kit",
        "calibration": "mount-v1",
        "source": "synthetic",
        "boundary_error_ms": 10,
        "active_ns": [[0, 5000000000], [10000000000, 15000000000]],
    }
    spec.update(changes)
    device = DeviceDescriptor("demo", "sim", "test", (GNSS, HR, IMU, VIDEO))
    manifest = SessionManifest(
        f"trial-{day}",
        f"2025-01-{day:02}T00:00:00Z",
        sport,
        "field",
        athlete,
        (device,),
        metadata={"generator": "demo"} if generator else {},
    )
    with SessionWriter(root, manifest) as writer:
        writer.write_metadata("field_profile_v1", spec)
        for n, t in enumerate([0, 1, 2, 3, 4, 7, 10, 11, 12, 13, 14]):
            ns = t * 10**9 + 500000000
            for topic, payload in [
                (GNSS, {"speed_mps": speed, "speed_error_mps": 0.1}),
                (HR, {"bpm": 200 if t == 7 else 100}),
                (IMU, {"gx": 3, "gy": 4, "gz": 0}),
                (VIDEO, {}),
            ]:
                writer.append(
                    SensorEvent(
                        manifest.session_id,
                        "demo",
                        topic,
                        n,
                        ns,
                        payload,
                        None if bad_clock else ns,
                        1,
                    )
                )
    return writer.root


def test_cli(tmp_path):
    paths = [fixture(tmp_path, i, speed=4 if i == 4 else 2) for i in range(4, 0, -1)]
    report = json.loads(
        subprocess.check_output([sys.executable, "-m", "motionos.cli", "field-profile", *paths])
    )
    rows = report["groups"][0]["sessions"]
    assert not rows[2]["comparison"]
    assert rows[3]["comparison"]["pace_s_per_km"] == {
        "n": 3,
        "baseline": 500,
        "mad": 0,
        "delta": -250,
    }
    assert rows[3]["metrics"]["observed_distance_m"] == 32
    assert rows[3]["metrics"]["median_hr_bpm"] == 100
    assert rows[3]["metrics"]["median_wrist_rate_rad_s"] == 5
    assert rows[3]["samples"][VIDEO] == 10
    assert rows[3]["speed_error_contribution_m"] == pytest.approx(0.8)


@pytest.mark.parametrize("sport", BOUTS)
def test_sport(tmp_path, sport):
    row = field_profile([fixture(tmp_path, sport=sport)])["groups"][0]["sessions"][0]
    assert ("observed_distance_m" in row["metrics"]) == (sport != "bouldering")
    assert ("median_inter_attempt_s" in row["metrics"]) == (sport == "bouldering")
    assert ("moving_fraction" in row["metrics"]) == (sport == "soccer")


@pytest.mark.parametrize(
    "changes",
    [
        {"bad_clock": True},
        {"active_ns": [[0, 10**9], [1, 10**9]]},
        {"speed": -1},
        {"calibration": ""},
        {"generator": True, "source": "recorded"},
        {"klip_sha256": "bad"},
        {"session_id": "wrong"},
    ],
)
def test_invalid(tmp_path, changes):
    with pytest.raises(ValueError):
        field_profile([fixture(tmp_path, **changes)])


def test_isolation(tmp_path):
    a = fixture(tmp_path)
    b = fixture(tmp_path, 2, source="recorded")
    c = fixture(tmp_path, 3, athlete="other")
    d = fixture(tmp_path, 4, equipment="changed")
    assert len(field_profile([a, b, d])["groups"]) == 3
    for pair in ([a, a], [a, c]):
        with pytest.raises(ValueError):
            field_profile(pair)


def test_gap(tmp_path):
    row = field_profile([fixture(tmp_path, active_ns=[[0, 15 * 10**9]])])["groups"][0]["sessions"][
        0
    ]
    assert row["metrics"]["observed_distance_m"] == 16
    assert "pace_s_per_km" not in row["metrics"]


def test_margin(tmp_path):
    row = field_profile([fixture(tmp_path, boundary_error_ms=600, klip_sha256="a" * 64)])["groups"][
        0
    ]["sessions"][0]
    assert row["samples"][HR] == 6
    assert row["bout_error_s"] == 1.2
    assert row["klip_sha256"] == "a" * 64
