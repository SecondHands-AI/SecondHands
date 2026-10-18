# Custom Forward Knee-Lift Balance — Output Specification

Status: user-designed demonstration task with proposed digital outputs. **Not a validated clinical instrument.** Administration owner: [forward knee-lift task](custom-forward-knee-lift-balance.md). Interpretation owner: [completion examples](BENCHMARKS_AND_EXAMPLE_DATA.md#5-custom-forward-knee-lift-balance).

## 1. Core task measurements — must have

- Separate attempt record for each side, explicitly identifying lifted leg and stance leg.
- Hold duration in seconds, capped at the five-second task target; no combined clinical score.
- Cue, foot-off, target-reached, foot-down, and termination timestamps where observable. These are different events, not interchangeable timestamps.
- Detection of two-foot starting stance, forward knee lift, unsupported hold, and return to two-foot stance.
- Whether the five-second target was reached, plus early-end reason: touchdown, hop/step, support, assistance, or participant stop.
- Completed / ended early / supported / not attempted status; starting foot spacing and arm position.

Timing starts at foot-off. End at five seconds or the first terminating event under the protocol. If the foot lowers after the five-second cue, retain foot-down time separately from the capped hold. A 4.9-second hold must not become completed through display rounding. A forward lift has no prescribed height/angle threshold in this task.

## 2. Additional digital movement measurements — exploratory

- Knee-lift/lowering durations, relative knee elevation, and movement consistency.
- Trunk lean, pelvis motion, stance-knee image-plane angle, and corrective movements.
- Number/timing of hops, touches, or suspected support events, with human review where contact is unclear.
- Descriptive side-to-side hold difference with explicit lifted/stance labels.

Do not label pixel motion as center-of-pressure sway, infer force distribution, or apply pathological asymmetry cutoffs. Frontal video may not measure forward hip flexion or foot clearance reliably. Use normalized displacement unless spatial calibration is available, and distinguish image-plane from anatomical angles.

## 3. Measurement quality and reproducibility

- Confidence and visibility for hips, knees, ankles, feet, hands, and support surfaces as relevant.
- Side-identity continuity, occluded ground contact, missing frames, and tracking interruption durations.
- Camera geometry, floor reference, footwear, arm position, and any protocol adaptation.
- Per-side/per-metric validity and overall QC: pass / review / invalid, with reasons.
- Model, scoring-software, and task versions; device/backend; defined inference latency in milliseconds.

Task completion, technical QC, and clinical interpretation are separate. QC pass is not normal balance. Do not infer successful unsupported stance from a raised knee alone. Use unknown for unobservable support/contact; manual verification may resolve the event. Confidence thresholds remain versioned implementation choices requiring validation.

## 4. Research/demo assessment record

Use the common assessment structure: pseudonymous participant ID, study/visit ID when applicable, assessment ID, task/version, acquisition date/time with timezone, side-specific attempt IDs, lifted/stance side, hold/event times, completion status, support and reason codes, exploratory measurements, and QC.

Retain value, units, method, validity, and missing reason for each metric. Use null for unavailable duration, not zero. Link timestamps to the same monotonic video timeline and preserve original measurements plus reviewer corrections, identity, time, and rationale. Export clinical classification as `reference_not_applicable`; five seconds is a task target, not a normal/abnormal benchmark or evidence of trial-endpoint validity.
