# Local field profile

Use this exploratory report alongside the [reviewed baseline](personal-movement-baseline-v1.md).
It never writes a receipt, diagnoses health or estimates skill. Keep bundles, reports and
the KLIP archive private. Even IDs, timestamps, digests and aggregates can identify a person.

## Weekend ski pilot

1. Before leaving, verify a short Watch capture actually exports a readable M0 field
   bundle. Check placement, battery, available space and clock alignment. Record
   a stationary interval to inspect gyro bias. Keep the same mount and equipment.
   If no compatible GNSS exporter is available, omit that stream.
2. While stationary, record a visible sync gesture with the watch and optional camera
   at the start and end. Use the existing clock fit and check an independent gesture.
   Include residual drift, frame precision and manual marking error in the boundary
   allowance. If timing is unknown, defer comparison.
3. Record two or three ordinary descents of the same section in one session.
   Note snow, terrain, equipment and visibility. Mark starts and stops afterward,
   excluding lifts, queues and breaks. Repeat on day two if conditions match.
   Keep different contexts separate. Four comparable independent sessions are needed
   for a first delta. Never split one outing just to reach the threshold.
4. Archive any camera footage using KLIP's existing card workflow. Optionally copy
   the selected archived clip's files[].sha256 from its manifest.json into klip_sha256.
   This local join key is syntax checked only. It neither verifies media nor establishes
   alignment. Review video separately before interpreting motion.

## Run

Install with python -m pip install -e . in a virtual environment. For each trusted
M0 field bundle, add metadata/field_profile_v1.json alongside existing evidence.
Leave its manifest and raw journals intact. Example for a synthetic fixture only:

```json
{
  "session_id": "trial-1",
  "source": "synthetic",
  "protocol": "section-a-packed",
  "equipment": "kit-a",
  "calibration": "left-wrist-v1",
  "boundary_error_ms": 100,
  "active_ns": [[10000000000, 90000000000], [200000000000, 290000000000]]
}
```

Use recorded only for genuine captures. Source is operator-declared. A generator
tag prevents marking simulations as recorded. Match session_id and use a stable
pseudonymous athlete_id. Mark ordered, non-overlapping [start,end) intervals
in session nanoseconds. Use the same calibration label only for equivalent setups.

```sh
motionos field-profile private/trial-1 private/trial-2
```

Sport keys are ski, mountain_bike, skateboard, longboard, scooter, bouldering,
soccer and trail_run. The JSON groups by sport, protocol, equipment, calibration
and source. It sorts by capture time and compares each available metric against
at least three earlier values using median and median absolute deviation (MAD).
MAD describes variability, not sensor accuracy. Compare only equivalent sensor
coverage. Sample medians can be biased by sparse or irregular sampling.

## Measurement limits

- Each bout duration has twice the declared boundary error. Samples within the
  margin are excluded. Streams must have one declared device, strictly increasing
  session_time_ns and positive sync_quality. These checks do not certify alignment.
- Optional /body/watch/hr uses bpm. /body/watch/imu uses gx, gy, gz in rad/s
  for angular speed magnitude. /camera/pose3d counts events only. Sensor accuracy
  for HR and gyro remains unknown. Bouldering reports time between attempts.
- Optional /body/gnss uses nonnegative speed_mps and positive speed_error_mps.
  Integrate trapezoids within each bout across consecutive sequences at most
  two seconds apart. Integrated speed error excludes timing and missing data.
  Distance is partial and excluded from comparisons. Below 80% duration coverage
  suppress mean speed, soccer moving fraction (both endpoints exceed reported
  error) and trail pace. These cutoffs are exploratory. No GNSS performance
  metrics are assigned to bouldering. No raw coordinates are needed.
