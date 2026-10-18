# Two-Minute Step Test — Output Specification

Status: proposed output requirements, not verified automated performance. Administration owner: [step-test protocol](two-minute-step-test-protocol.md). Reference interpretation: [benchmarks](BENCHMARKS_AND_EXAMPLE_DATA.md#4-two-minute-step-test).

## 1. Core clinical measurements — must have

- Number of qualifying **right-knee raises** in the 120-second window; do not sum both knees or double the score.
- Measured target height and its anatomical definition: midway between kneecap midpoint and iliac crest height.
- Start-cue, scheduled end (cue plus 120 seconds), and actual stop timestamps; elapsed duration if terminated early.
- Detection of ready stance, alternating stepping, rest, restart, and end states.
- Right and left knee target attainment observations and qualifying, rejected, or uncertain repetition events with reasons.
- Completed / completed with rests / stopped early / not attempted status, plus support use and assistance.

Both knees must reach the required height while the score counts only the right. The timer continues during rests and tracking gaps. A right raise counts once, not once per frame above the target; it must reach the target within the timed window. Clinical review must resolve how failures of alternating form affect scoring before an automatic acceptance rule is deployed. Retain partial counts after early termination without extrapolating to 120 seconds.

## 2. Additional digital movement measurements — exploratory

- Per-side raise timestamps, intervals, normalized knee height, and clearance relative to the target.
- Cadence with an explicit definition (all raises/minute versus qualifying right raises/minute).
- Counts in successive time windows and changes in cadence over the attempt.
- Rest count/duration, active stepping time, and incomplete-height attempts.
- Hip/knee image-plane angles, movement variability, trunk motion, and candidate left/right differences.

Cadence decline is an observed movement pattern, not a validated fatigue diagnosis. Anatomical angles, absolute displacement, and velocity require appropriate calibration and visibility. A model's hip keypoint is not automatically the iliac crest used to set the target.

## 3. Measurement quality and reproducibility

- Confidence and occlusion for both hips, knees, and feet; anatomical side identity, including mirrored previews.
- Physical target verification, camera/target alignment, support visibility, and calibration method.
- Missing frames, tracking interruption intervals, duplicate-event checks, and uncertainty in counts.
- Per-metric validity and overall QC: pass / review / invalid; source-specific reason codes.
- Model/scoring/protocol versions, device/backend, and inference latency in milliseconds with its definition.

Pass refers to configured measurement checks, not clinical normality. No confidence or angle tolerance is approved here. Preserve a manually verified total separately from an incomplete automatic count. A support-assisted variant is not automatically a sensor failure; document its comparability separately.

## 4. Clinical trial output

Export pseudonymous participant ID, study/visit ID, assessment ID, test/protocol version, acquisition date/time with timezone, target definition and height, practice/support details, elapsed duration, qualifying right count, event-level observations, rests, exploratory metrics, and completion/QC status.

Metric entries require value, units, method, validity, and reason when unavailable. Keep rejected and uncertain events auditable. Use null rather than a fabricated final count when critical intervals are missing; partial observed counts remain separately labeled. Synchronize events on a monotonic clock with video and retain original results, reviewer corrections, identity, timestamp, and rationale. Any percentile comparison must use suitable study metadata and protocol compatibility, not demographics inferred from the face.
