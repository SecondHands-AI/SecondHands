# Custom Sideways Leg-Lift Balance — Output Specification

Status: user-designed demonstration task with proposed digital outputs. **Not a validated clinical instrument.** Administration owner: [sideways leg-lift task](custom-side-leg-lift-balance.md). Interpretation owner: [completion examples](BENCHMARKS_AND_EXAMPLE_DATA.md#6-custom-sideways-leg-lift-balance).

## 1. Core task measurements — must have

- Separate record for each side, identifying lifted leg and stance leg.
- Observed starting stance: feet together and heels touching, or documented adaptation.
- Hold duration in seconds capped at five seconds; target reached yes/no/unknown.
- Cue, foot-off, five-second target, foot-down/return, and early termination events with timestamps where observable.
- Detection of two-foot stance, sideways lift, hold, and return; movement-direction deviations retained separately.
- Completed / ended early / supported / not attempted status and reasons for touchdown, hop/step, support, assistance, or stop.

Timing starts at foot-off and ends at five seconds or the first terminating event. Preserve actual foot-down time separately when lowering follows the target cue. No hip-angle cutoff is defined: do not introduce a 15-, 30-, or 45-degree requirement. A forward knee lift is a direction deviation requiring review, not automatically a successful sideways attempt.

## 2. Additional digital movement measurements — exploratory

- Lift/lowering duration, relative lateral ankle/knee displacement, and hold-position variability.
- Image-plane leg-to-trunk angle with explicit coordinate definition; anatomical hip abduction only if the measurement method supports it.
- Trunk lean, pelvis movement, stance-knee behavior, corrective hops/steps, and suspected support events.
- Side-to-side differences in duration or movement extent, reported descriptively without clinical cutoffs.

Normalize displacement unless calibrated metric measurements are available. A two-dimensional angle is not automatically a three-dimensional joint angle, and tracked body motion is not force-plate sway. Do not make unsupported claims about weakness, pain, fatigue, or neurological disease.

## 3. Measurement quality and reproducibility

- Landmark confidence, anatomical side identity, foot/floor visibility, and support-surface occlusion.
- Camera geometry, starting floor position, footwear, arm position, and any setup adaptation.
- Frame timing, dropped frames, tracking interruptions, and uncertainty in foot-off/touchdown events.
- Per-side/per-metric validity and overall QC: pass / review / invalid with reasons.
- Model/scoring/task versions, device/backend, and inference latency in milliseconds with its definition.

QC pass means configured measurement checks passed, not normal balance. Do not infer an unsupported hold where hand contact is invisible. Preserve uncertain observations for review rather than filling gaps with assumed success. Any confidence or movement-direction tolerance must be documented and independently evaluated before clinical use.

## 4. Research/demo assessment record

Export pseudonymous participant ID, study/visit ID when applicable, assessment/task/version, acquisition date/time with timezone, per-side attempt ID, lifted/stance side, starting-position observation, hold times, event timeline, direction deviations, support, exploratory measurements, and completion/QC reasons.

Every metric needs value, units, method, validity, and missing reason. Use null for unmeasured values and no adopted angle threshold. Align event offsets to one monotonic video clock. Preserve raw outputs and reviewer corrections with identity, timestamp, and rationale. Clinical classification is `reference_not_applicable`; do not convert the five-second target into a validated normal/abnormal score or combine both sides into a clinical composite.
