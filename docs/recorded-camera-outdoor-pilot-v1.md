# MotionOS recorded-camera intake and outdoor first-light pilot

Status: intake metadata implementation only; no physical or pose qualification.
Companion to roadmap PR #146. Keep the existing fixed-camera workflow unchanged.

## Product hypothesis

A recreational athlete should get value from an existing clip before purchasing
hardware or committing to structured sessions. Import, preview, discover attempts,
compare two attempts, and export a useful replay. Research mode is opt-in.
The persistent movement model, not generic chat or search, is the product.

## First implementation

Install FFmpeg/ffprobe and the existing editable Python package. Run locally:

```sh
python -m motionos.recorded_camera_intake /path/to/original.mp4 --flight-mode hover
```

The command prints a JSON receipt; it does not alter, upload, or copy the video.
Save stdout to a private derived-artifact location, never over the source file.
The receipt binds the original bytes to SHA-256 and records selected stream
metadata, rational frame rates, native stream timebase and start PTS when
present, rotation metadata and reported container duration. Missing values
remain null. Flight mode is user-declared, not telemetry. Source paths and GPS
metadata are deliberately excluded from the receipt.

This is not a native per-frame PTS index, video decode verification, camera
trajectory, intrinsics calibration, clock alignment or pose reconstruction.
Even hover mode is treated as unknown/moving. No Watch is required.

## Capture pilot: 10–15 minutes of activity

Use an open permitted area, check airspace/site restrictions, maintain safe
separation from people and animals, and follow applicable flight rules. Stop
the activity if necessary to supervise the drone safely. A fixed phone camera
is the alternative when solo flight is unsafe or not permitted.

- Standard SDR 4K60 where the selected camera/mode supports it; use 1080p60
  if storage is constrained. Preserve original files and native time.
- Start with a 20–30 second full-body hover clip: ordinary stance, a few
  comfortable movements, then a stationary pose. Keep hands and feet visible.
- Record two or three short attempts of a familiar activity with a consistent
  angle and distance, approximately 20–40 seconds each.
- Record one short side-track or follow clip only if safe and permitted.
- Optional orbit: separate visual reconstruction test, not simultaneous
  calibrated multiview. Avoid extreme overhead angles initially.
- Optional Watch recording: clear shared arm-motion landmarks while safely
  stationary at start/end; add a middle landmark for long clips. Review actual
  correspondence rather than trusting device wall clocks.
- Import original files via desktop transfer or original export, not a
  transcoded social-media copy. Never publish identifiable footage in this repo.
- Record activity, stance (if relevant), mode, approximate conditions and
  one subjective note. No compulsory annotation during movement.

Retain successful and unsuccessful attempts. The same protocol on another
day tests repeatability; no biomechanical claim follows from one good clip.

## Delivery sequence

1. Native decoded PTS index and rotation/crop-aware thumbnails; test VFR,
   corrupt clips, duplicate sources, missing timestamps, and orientation.
2. Low-cost person tracking, visibility and attempt segmentation; decline
   unsupported frames, identity swaps or clipped joints. Compare with manually
   annotated attempts and preserve frame coverage.
3. Source-local overlay and scrubber; reuse Action 4 replay conventions
   without assuming fixed camera or required Watch.
4. Moving-camera experiments: benchmark GVHMR and WHAM against simultaneous
   fixed-camera recordings, then assess scale, gravity, drift, foot sliding and
   camera motion. Do not treat background motion on grass as reliable SLAM.
5. Comparison experience: align repeated same-task attempts by movement phase;
   show source evidence, context, missingness and uncertainty. Provide optional
   synchronized Watch timeline only after reviewed native-time alignment.
6. Optional private coach/AI access: typed metric exports and source intervals,
   rather than reanalyzing all raw media for every question.

## Release gates (proposed product targets)

- One real drone clip imports without Watch or a 120-second Indo Board run.
- Original bytes unchanged; repeat import has the same source digest.
- First replay works with no research forms, without hallucinated pose when
  the person is absent, and with exact source timestamp seeking.
- Users can compare two attempts and explain one useful difference.
- Measure upload/transfer, compute time, failure rate and return usage; target
  at most 3 interactions after selecting a clip, and a preview within 60 s for
  a 30 s clip on a declared benchmark machine, not an asserted current SLA.
- Pilot with 5–10 consenting recreational athletes before expanding scope:
  compare against ordinary video review and generic multimodal AI. Evaluate
  task completion, repeat use and claim accuracy, not just visual appeal.

No clinical, fatigue, injury, muscle activation or physical qualification
claims in this slice. Preserve evidence and private-data governance.


## Frame indexing and first-look contact sheet (implemented after intake)

Use a short original MP4 or MOV, with FFmpeg installed. Keep output in a private
directory outside the public repository.

```sh
python -m motionos.recorded_frame_index "/path/to/clip.mp4" \
  --flight-mode hover --sample-hz 5 > /path/to/private/frame-index.json

python -m motionos.recorded_clip_preview "/path/to/clip.mp4" \
  --flight-mode hover --output /path/to/private/preview.html
```

Open the HTML in any local browser. It is a self-contained contact sheet with
up to 12 evenly selected native frames, timestamps relative to the first
decoded PTS, raw native PTS and frame identifiers. It reports observed frame
span, count and largest timestamp gap. FFmpeg showinfo must agree with the
indexed native PTS and timebase before any thumbnail is presented. The original
digest is reverified after processing. No uploaded footage, browser network
dependencies, pose inference, activity recognition or metric geometry.

The frame index refuses missing/non-increasing native PTS rather than inventing
them from nominal FPS. An irregular PTS step is not automatically a dropped
frame. The sample plan selects nearest real frames within half a target period,
deduplicates them, and reports missed targets. The pilot limits are 120 seconds,
2 GiB and 30,000 decoded frames; subprocess timeout and post-capture size checks
are pragmatic local safeguards, not a hardened sandbox for hostile media.
Thumbnails are not a video player; relative PTS is not a verified browser seek
mapping. Rotation/variable-rate footage still needs real-device testing.

Run the targeted tests:

```sh
python -m pytest -q tests/test_recorded_camera_intake.py \
  tests/test_recorded_frame_index.py tests/test_recorded_clip_preview.py
```

The generated MP4 integration tests require FFmpeg and ffprobe; without them
these tests skip. The next vertical slice is sampled person detection and
visibility, source-local pose overlay, episode proposal/review, then comparison.


## Sampled person screening (experimental baseline)

Install the optional video extra, then run the new module:

```sh
python -m pip install -e '.[dev,video]'
python -m motionos.recorded_person_screen "/path/to/clip.mp4" \
  --flight-mode hover > /path/to/private/person-screen.json
```

This uses OpenCV's local default HOG/SVM pedestrian detector at approximately
1 Hz, at most 120 sampled frames, and a maximum image side of 960 pixels.
It reuses source-PTS-verified frame extraction and rechecks the source digest.
No model download, Watch connection or remote processing is required.
The detector is a deliberately simple baseline, expected to be unreliable
for overhead views, unusual poses, small subjects and equipment occlusion.
Its output is not a calibrated confidence probability.

Framing labels distinguish no detection, multiple candidates, edge proximity,
small candidates, unsupported dimensions and a single framed candidate.
A single candidate is not proof of full-body visibility, identity or accuracy.
The report groups at least three consecutive suitable samples, splitting at
rejected observations or gaps over 1.5 seconds. The last sample can be omitted
by the 120-sample cap; inspect the actual sample list. These intervals are
candidate review windows, not athletic attempts or uninterrupted tracks.

Before adopting a stronger detector, annotate a small held-out set of original
drone clips across hover, side-track and follow views, including empty scenes,
bystanders, cropped limbs, overhead views and fast motion. Report per-view
detection precision/recall, ambiguous frames, identity switches for future
tracking, and latency. Do not tune and evaluate on the same footage.
Next: render review-window overlays, implement a model-neutral pose adapter,
benchmark a modern pose model, and compare against manual video review.

CI now installs FFmpeg and the optional video extra to exercise generated
MP4 and empty-scene integration tests. No physical footage qualification yet.


## One-command Movement Explorer

The previous screening revision dce222d passed CI run 47013438686: 306
Python tests, Ruff, replay UI, shared Swift tests and both Apple host builds.
That result applies to the previous revision only.

Run the new visual review directly from the original local video:

```sh
python -m pip install -e '.[dev,video]'
mkdir -p "$HOME/MotionOSReviews"
python -m motionos.recorded_movement_review "/path/to/original.mp4" \
  --flight-mode hover --output "$HOME/MotionOSReviews/first-review.html"
```

Open the resulting HTML in a local browser (on macOS, use
`open "$HOME/MotionOSReviews/first-review.html"`). Use a new output filename
on each run; the CLI deliberately refuses overwriting existing files.
The report shows all sampled images, detector boxes that can be toggled,
framed/needs-review filters, native timestamp links and candidate windows.
The sampled timeline is ordinal, not proportional to time. It does not
seek or play the original video. The same bytes are reused for detection
and rendering, with each sample's JPEG hash verified. No additional decode
pass or browser network access is required. The report itself contains
private images and should remain outside this public repository.

Next qualification: run the new full CI, inspect the HTML on desktop and
mobile with a real hover clip, then measure sample recall and latency against
manual annotations. Modern pose estimation and same-task comparison remain
separate work; no attempt recognition, tracking or biomechanics claims.


## Sampled pose explorer

Previous review head eed35c1 passed all three workflows (311 Python tests,
Ruff, replay UI, shared Swift and both Apple host builds) in run 47015203224.

The next slice introduces a backend protocol, canonical 33 named landmark
layout, explicit normalized display-image coordinates, per-frame image hashes,
and a local MediaPipe Tasks IMAGE backend. Source PTS and source byte hashes
are retained. The exact task model bytes are hashed and passed to the backend.
The HOG detector is not a prerequisite for pose analysis. Multiple detected
poses, nonfinite/out-of-frame coordinates and absent/low visibility or presence
scores are withheld, not imputed. A single proposal does not establish identity.
The 0.5 score gate is a preliminary heuristic, not calibrated uncertainty.

Use a fresh Python 3.11/3.12 virtual environment for the optional pose extra
to avoid conflicting OpenCV distributions. FFmpeg remains required. Obtain
a trusted Pose Landmarker Lite or Full .task model via the official Google
documentation (https://ai.google.dev/edge/mediapipe/solutions/vision/pose_landmarker);
keep model and source media outside this public repo. No automatic model
download is performed by MotionOS.

```sh
python3 -m venv .venv-pose
source .venv-pose/bin/activate
python -m pip install -e '.[dev,pose]'
mkdir -p "$HOME/MotionOSReviews"
python -m motionos.recorded_pose_review "/path/to/clip.mp4" \
  --model "/path/to/pose_landmarker_full.task" --sample-hz 2 \
  --output "$HOME/MotionOSReviews/pose-review.html"
```

Use recorded_pose with the same source/model/sample arguments (without
--output) to emit JSON. Run recorded_pose_review for self-contained HTML with
toggleable skeletal lines, native timestamps, and accepted landmark counts.
Both commands use the source-verified frame extraction path and independently
process each sample. The default 2 Hz is for inspection, not dynamic analysis;
1–10 Hz is supported with a 300 sample budget. Shorten clips or lower the rate
when that budget is exceeded. Existing 120-second/2-GiB intake limits apply.

The authored fixture-backend tests exercise abstention, invalid landmarks,
native PTS, image binding and generated MP4-to-HTML flow. These do not qualify
actual MediaPipe inference, accuracy, browser rendering or speed. First
physical gate: run the actual Lite and Full model on original drone/phone
clips; inspect overlays and manually annotate a held-out selection for joint
visibility, localization error, detection recall, and compute latency. No
continuous identity tracking, 3D, cross-session comparisons, physiological
inferences or movement scores are established by this slice.
