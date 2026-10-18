# Four-Meter Gait Speed — Output Specification

Status: proposed output requirements requested by the user, not a claim of implemented or validated measurements. Administration owner: [standing-start gait protocol](four-meter-gait-speed-protocol.md). Reference interpretation: [benchmarks](BENCHMARKS_AND_EXAMPLE_DATA.md#3-four-meter-gait-speed).

## 1. Core clinical measurements — must have

- Measured course distance (meters; target 4.00) and standing-start/usual-pace protocol identifier.
- Separate trial records for both walks: elapsed time in seconds, speed in m/s, completion status, and missing-trial reason.
- Start-cue timestamp, first-foot-lift timestamp, and finish timestamp when one foot has completely crossed the finish boundary.
- Detection of ready/standing, walking, and finish-crossing states, with uncertain observations retained as unknown.
- Selected trial identifier, selected time, and selected speed: choose the faster valid trial, not the average. If only one is valid, record that limitation.
- Incomplete, assisted, or protocol-deviation status and reasons; record walking aid and footwear.

Timing starts at foot lift, not the cue. Speed = measured course distance / elapsed time. Do not use torso crossing as a substitute for the prescribed foot event. An absent or nonpositive time produces no speed.

## 2. Additional digital movement measurements — exploratory

- Step count, step timestamps, cadence in steps/minute, and step-time variability when foot events are observable.
- Start hesitation: time from cue to first foot lift, separately from the clinical elapsed time.
- Pauses, acceleration/deceleration patterns, and relative trunk or pelvis movement.
- Hip/knee image-plane angles and range of motion where visible.
- Step length, stride length, and instantaneous speed only with suitable spatial calibration; report units and calibration method.
- Left/right timing differences and compensatory-movement candidates only where both sides are reliably tracked.

Label these experimental. Do not infer ground contact, anatomical 3D angles, or centimeters from uncalibrated image coordinates.

## 3. Measurement quality and reproducibility

- Keypoint confidence by landmark and relevant event; missing-foot intervals, occlusion, and tracking interruptions.
- Visibility of start/finish boundaries, distance-calibration record, frame timestamps, dropped frames, and camera setup.
- Per-metric validity plus overall QC: pass / review / invalid. Pass means configured measurement checks passed, not normal health or clinical validation.
- Model and scoring-software versions, protocol version, device/backend, and inference latency in milliseconds with its definition.
- Preserve manual and automated results separately. Walking aids or face loss alone must not automatically invalidate observable gait timing.

No confidence threshold is approved by this document. Record configured thresholds and their version. Do not interpolate an unobserved critical timing event into a definitive result.

## 4. Clinical trial output

Export pseudonymous participant ID, study/visit ID, assessment ID, test type, protocol/version, acquisition date/time with timezone, trial IDs, aid, measured distance, start/end events, raw times, calculated speeds, selected-trial rule, available exploratory metrics, and QC/reason codes.

For every metric retain value, units, method (manual/automated/reviewer-corrected), availability, and reason if missing. Use null rather than zero for unavailable values. Store event offsets on one monotonic clock aligned to the video and retain original outputs alongside reviewer identity, decision, correction, and timestamp. Clinical benchmark interpretation is a separate optional field requiring population and protocol compatibility.
