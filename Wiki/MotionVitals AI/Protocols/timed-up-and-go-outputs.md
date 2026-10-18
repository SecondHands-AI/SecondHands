# Timed Up and Go — Output Specification

Status: proposed output requirements requested by the user; implementation and measurement validation remain separate. Administration owner: [TUG protocol](timed-up-and-go-protocol.md). Reference interpretation: [benchmarks](BENCHMARKS_AND_EXAMPLE_DATA.md#2-timed-up-and-go).

## 1. Core clinical measurements — must have

- Total completion time in seconds from the start cue to buttocks contact with the seat on return.
- Start-cue and completion timestamps; actual stop timestamp and reason for an incomplete attempt.
- Detection of initial seated position, rising, outward walking, far-end turning, return walking, and return to sitting. States must allow unknown or overlapping transitions rather than forcing every frame into a confident label.
- Course length (target three meters), chair configuration, walking aid, normal-pace instruction, and practice-trial status.
- Completed / incomplete / assisted / not attempted status, with protocol deviations and reasons separately recorded.

The final turn and descent may overlap: total time must use the defined start and seat-contact events rather than a sum of loosely defined phase times. Start timing at the cue, not first movement. Do not treat a turn alone as test completion.

## 2. Additional digital movement measurements — exploratory

- Cue-to-first-movement delay; rise and descent durations.
- Outward/return walking and turn durations, using explicit versioned event definitions.
- Steps and pauses per segment, cadence, turn-step count, and turn direction.
- Trunk lean, hip/knee image-plane angles, and relative pelvis displacement.
- Relative/normalized rising velocity; metric velocity only with reliable spatial calibration.
- Candidate asymmetry, hesitation, or compensatory movements, subject to visibility and review.

Do not call the total six-meter route divided by total TUG time “gait speed”: that time also contains transfers and turning. Segment walking speed needs its own verified distance and timing. These outputs do not independently establish fall risk or neurological impairment.

## 3. Measurement quality and reproducibility

- Landmark confidence, foot/hip occlusions, person-identity continuity, and tracking gaps by phase.
- Visibility of chair and turn marker, frame timing, camera position, and course measurements.
- Per-metric validity and overall QC: pass / review / invalid, with reason codes.
- Model, scoring-software, and protocol versions; device/backend; inference latency in milliseconds with measurement definition.
- Separate face visibility from body-pose validity. Looking away during TUG is expected; it can make facial outputs unavailable without invalidating observable total time.

Pass denotes configured measurement checks, not normal clinical performance. Record confidence thresholds as versioned configuration; none are established here. Retain manual timing separately if automation loses a critical event. Do not hide a tracking interruption by carrying forward stale pose coordinates.

## 4. Clinical trial output

Export pseudonymous participant ID, study/visit ID, assessment/attempt ID, TUG protocol/version, acquisition date/time and timezone, chair/course/aid details, total time, start/completion events, sequence observations, exploratory phase measurements, and completion/QC status with reasons.

Each metric needs units, method, validity, and missing-value reason. Use null for unavailable completion time and retain elapsed time before termination separately. Event offsets must share a monotonic clock aligned to video. Preserve original output and any reviewer correction with reviewer identity, timestamp, and rationale. Add clinical-reference flags only after checking the intended population and protocol; quality pass is not a clinical pass.
