# MotionOS: athletic and biological profile program v1

Status: proposal, not implemented or physically qualified. Builds on M0/M1, not a replacement package. Preserve the existing 120-second Indo Board protocol and production capture behavior. This repository is public: no individual clinical records, scans, videos, identifiers or personal health values belong here.

## Objective

Turn synchronized observations into a longitudinal, explainable profile of physical capacity, control, task strategy, exertion, recovery and learning. Support video-only inference with explicit observability limits, with optional synchronized wearables and instrumented teacher data. Recorded video is the portable input contract; live streams are optional capabilities, not prerequisites.

## Existing dependencies and consolidation

- Main: SensorEvent, append-only journals, affine clock mapping, personal body model, replay, QC and physical qualification.
- Review #135 (field guide) and #136 (capture audit) before first physical capture; do not conflate software CI with device qualification.
- #127/#124 local athlete and context; #131 control insights; #128/#129 gap-aware dynamics and evidence provenance.
- #132–134 teacher-data source binding and pressure reference labels; #137–139 calibrated kinematics, multiview and OpenSim handoff.
- #140 recovery experiment, #143/#144 canonical effort/rest journal. Inspect exact bases, CI, dependency overlaps and current status before merging any stack.
- #93–95 reference comparison, Player Card and repeatability. Reuse compatible contracts rather than duplicate them.
- Keep physical capture readiness separate from experimental integrations.

## Scientific contract

Model morphology (slow), persistent capability (slow), temporary physiological state (fast), sport-specific skill, task/environment demands, measurement quality and outcome separately. Do not infer a diagnosis, injury probability, psychological state, neural firing, or actual muscle force from video. Evidence classes: measured, reconstructed, model-derived, simulated, unavailable. All metrics declare units, reference frames, algorithm version, source hashes, calibration, validity, uncertainty and applicable tasks. Unknown is not zero. No single composite health/athletic score in v1.

Capability families: mobility, strength, power, aerobic/local/postural/repeated-effort endurance, balance, coordination, precision, agility, perception-action coupling, mechanical economy, adaptability, acquisition/retention/transfer. Separate capacity from demand, strategy and outcome. Transfer graph must separate shared anatomy, mechanical similarity and demonstrated transfer.

## Canonical data contracts (proposed; reconcile existing schema before coding)

- RecordingAsset: subject/session pseudonym, source digest, native PTS/timebase, encoding/rotation, camera identity, intrinsics status, timing alignment receipt and error, access scope.
- Episode: session, native and mapped interval, task/protocol version, stance, equipment/environment, event type, context, source span, eligibility/missingness.
- MetricObservation: metric/version, value/unit or unavailable reason, evidence class, anatomical/task frame, confidence or uncertainty, source and dependency digests, quality flags.
- CapabilitySnapshot: capability/version, reference population or within-person baseline, comparable observation IDs, estimate/interval, coverage, freshness, assumptions.
- Exposure/Response: behavior/activity and time, dose, source, physiological signal, native timestamp, contextual covariates and temporal support.
- TransferEvidence: source practice, target task, baseline and retest protocol, exposure and comparison, effect/uncertainty, confounders, evidence tier.

Keep raw SensorEvent and manifest contracts unchanged unless a separate compatibility RFC is approved. Derived reports are content-addressed and independently versioned. Use existing local storage and replay; Parquet/Zarr/MCAP exports optional.

## Phase gates

### A. First Light and consolidation
Run existing 120 s Indo Board protocol on iPhone/Watch; optional fixed Action 4. Audit original export, capture completeness, clock anchors, source hashes, dropout and calibration. Preserve original run. No release promotion without physical receipt. Review stacked PR dependencies; do not blindly merge.

### B. Generalized recorded-video intake
Add HOVERAir PROMAX as external_recorded camera source, alongside phone and Action 4. Read original MP4 PTS (including variable frame rate), orientation, codec, available metadata and hashes; never invent telemetry. Match using visible sync cue or reviewed manual alignment and report uncertainty. Moving-camera path must not inherit fixed-rig calibration. Treat digital stabilization, crop, lens changes and scale drift as unknown unless calibrated. Start with 4K60 where appropriate. Test CFR/VFR, missing timestamps, corrupted media, duplicate files, occlusion and moving camera. Accept real source-bound replay without Watch; missing sensors remain missing. No dependency on vendor SDK or remote.

### C. Athletic profile vertical slice
Implement typed metric registry and adapters for source-qualified existing Indo control outputs: center-zone occupancy, direction changes, tracked recovery duration, matched-block variation, and stance context. Avoid renaming image-space movement as 3D. Reuse local athlete identity, Session Lens, Progress and reference ghost comparison. Display native units, protocol match, evidence coverage, uncertainty, and jump to source time. Tests: subject isolation, missing values, quality rejection, unit and version mismatch, duplicate evidence, task comparability and deterministic replay. No broad capability scores from one session.

### D. Physiological exposure and recovery
Import authorized HealthKit export first; later incremental native HealthKit queries. Distinguish workout intervals, HR samples, RHR, SDNN HRV, sleep, cardio fitness estimate, step metrics, effort and estimated energy. Keep source/device UUID, timezone and actual sampling cadence; dedupe overlapping workout/device records and preserve missingness. Reuse #140/143/144 effort/rest journal. Compare matched early/late/post-rest trials and user-reported local exertion. Session RPE x minutes is arbitrary internal workload, not force or calories. Do not infer local muscle fatigue from HR alone. Show HR alongside video only at available temporal resolution. Delayed retests distinguish performance from retention.

### E. Anatomy and biomechanics
Fit persistent measured anthropometry and optical scan to canonical body model; preserve asymmetry and calibration residuals. Do not recover actual internal anatomy from external geometry. Reuse #137–139 for source-bound metric reconstruction and OpenSim export/import. Candidate metrics: joint range, angular velocity, thorax-pelvis relative orientation, COM estimates, contact timing, stabilization time. Force/torque/power require sufficient external-force evidence or stated validated model assumptions. Compare generic and personalized inertia against reference and report uncertainty. Audit SKEL/OpenSim/OpenCap/GVHMR/WHAM/SIPP dependencies and model licenses before integration.

### F. Cross-sport and learning
First independent sport extension: caster-board propulsion or ordinary skating, with explicit board geometry, stance and repeated cycle definitions. Then climbing contact sequences and walking. Keep sport adapters thin, reuse task-relative motor primitives and shared metric IDs. Use repeated standardized anchors, matched difficulty and camera quality; split validation by session/day/sport, not frames. Begin deterministic features and within-person reliability before latent Bayesian capability estimates. Compare cross-view and cross-sport retrieval against generic video embeddings. Do not claim transfer without baseline, practice and retest evidence.

### G. Private clinical atlas and action-response research
Separate encrypted local private store for health records and scans; authorized FHIR/HealthKit imports only, no access assumption from a chat integration. Track source/date/units, clinician-defined goals and follow-up status; reconcile stale diagnoses and medication records. Keep clinical variables separate from athletic score and state inference. Report observational associations with confounders; no medication experiments, clinical diagnosis or causal claims from routine correlations. Public examples synthetic only. Export allowlist and explicit consent; never automatically export raw personal data.

## UI priorities
Today: recent activities and evidence-backed measurements, no opaque readiness score. Session Lens: synchronized raw video, skeletal/board overlay, HR and effort markers with gaps and quality. Progress: matched protocol comparisons, raw values, reference clips, uncertainty and missing data. Athlete atlas: drill down by capability, region, sport and evidence. Health atlas: separate private clinical views, freshness and follow-ups. Later: motor repertoire, transfer network, exposure-response explorer. Each claim links to source observation and algorithm provenance.

## First acceptance milestone
One real source-qualified Indo Board session plus one external recorded-camera import, with original video and time alignment preserved; render a comparable replay with five source-qualified control metrics and optional HR/effort timeline. Repeat session on a later day to demonstrate repeatability; no validated fatigue, injury, muscle or transfer claims until independent evidence exists. Record actual compute, memory, storage, capture and sync performance.

## Retention
Immutable source manifests; explicit review before source deletion, preserve benchmark originals and some ordinary/failed attempts. Cheap screening before expensive 3D/simulation; content-addressed derivatives and retained provenance. No automatic deletion of rejected clinical or research evidence.

## Out of scope
Public release of personal data, new sensor procurement as a prerequisite, new standalone application, live drone SDK integration, full muscle/organ simulation, automatic exercise clearance, and unvalidated clinical recommendations.
