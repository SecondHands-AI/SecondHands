# Five Times Sit-to-Stand — Output Specification

Status: output requirements supplied by the user on 2026-10-18. These specify intended behavior; automated implementation and measurement validation are not established by this document.

**Timing decision:** the participant starts seated, timing begins at the start cue, and timing ends at the fifth fully completed stand. Use this definition consistently across assessments and record the endpoint in every assessment record. The existing [administration draft](five-times-sit-to-stand-protocol.md) ends at fifth seat contact and has not yet been reconciled with this requirement. Do not combine results from these two endpoints or apply reference values without checking protocol compatibility; see [benchmark notes](BENCHMARKS_AND_EXAMPLE_DATA.md#1-five-times-sit-to-stand).

## 1. Core clinical measurements — must have

- Total completion time in seconds, from the start cue to the fifth fully completed stand.
- Number of completed sit-to-stand repetitions, with a target of five.
- Detection of seated, rising, fully standing, and descending positions; retain unknown states where visibility is insufficient.
- Start-cue and completion timestamps, aligned with the recording.
- Completed / incomplete / invalid test status, with the reason recorded separately from measurement quality.

Count a repetition when a rise from sitting reaches the defined fully standing position. Partial rises do not count. Require a return to sitting between counted stands. The fifth descent is outside the timed test: five completed stands contain four intervening stand-to-sit transitions. Record the operational posture/event definitions and their version so that the same criteria are used across assessments.

For incomplete attempts, retain the completed repetition count, stop time, and reason. Leave total completion time unavailable rather than substituting zero or elapsed time before termination.

## 2. Additional digital movement measurements — ideally capture if feasible

- Individual sit-to-stand transition time for each repetition.
- Stand-to-sit transition time for each of the four intervening descents.
- Average and peak rising velocity, expressed in relative or normalized units unless reliable spatial calibration supports metric units.
- Vertical hip displacement during each repetition, with the coordinate system and normalization recorded.
- Hip and knee joint angles and range of motion; distinguish image-plane estimates from validated three-dimensional measurements.
- Variability between repetitions, including timing and movement consistency; specify the statistic and number of valid repetitions used.
- Pauses between repetitions, using a defined and versioned pause-detection rule.
- Potential asymmetry or compensatory movements, only where the camera configuration supports reliable measurement.

These parameters are exploratory candidates for more sensitive digital functional outcome measures. They are not established clinical endpoints merely because they can be exported. Keep cue-to-first-movement delay separate from rise duration; include that delay in total completion time. Missing or unreliable measurements must remain unavailable rather than be inferred as normal.

## 3. Measurement quality and reproducibility

- Pose/keypoint confidence, including confidence at timing and repetition-count events.
- Missing or obscured body landmarks.
- Incomplete or partial repetitions.
- Camera tracking interruptions and their effect on each measurement.
- Measurement quality status: pass / review / invalid, with reason codes and per-metric validity.
- Model version and inference latency, with units and the latency measurement definition.
- Protocol and scoring-software versions, camera configuration, frame timing, calibration/normalization method, chair setup, and any arm use or assistance.

QC pass means the configured measurement checks passed; it does not mean normal clinical performance. Specify confidence and posture thresholds in versioned configuration rather than inventing clinical cutoffs. The test clock continues during tracking interruptions; an unobservable critical event can require review or invalidate automated timing. Preserve manual timing and reviewer corrections separately from the original automated result.

## 4. Clinical trial output

Generate an assessment record containing:

- Pseudonymous participant ID, study ID, visit, assessment ID, and attempt ID.
- Test type (5xSTS), protocol version, and explicit endpoint: fifth fully completed stand.
- Acquisition date/time and timezone; start-cue, completion, and any early-stop timestamps.
- Total completion time in seconds and number of completed repetitions.
- Per-repetition state events and individual movement measurements where available.
- Completion/invalidity status, protocol deviations, assistance, and early-stop reason.
- Overall QC status, QC reasons, and per-metric confidence, validity, units, and missing-value reasons.
- Model/scoring versions, inference latency, and relevant capture/calibration metadata.

Use one monotonic timeline for event offsets aligned to the video. Keep unavailable values null. Preserve original results and reviewer changes with provenance. Any reference-based interpretation must identify its source population and matching timing protocol; this specification does not establish diagnostic normal/abnormal thresholds.
