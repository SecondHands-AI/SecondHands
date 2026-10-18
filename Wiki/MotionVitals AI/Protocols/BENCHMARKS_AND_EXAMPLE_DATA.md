# Benchmarks and example data for the six protocols

Reviewed 17 October 2026. Covers every task currently in this Protocols folder. Published reference values below are descriptive comparisons or screening thresholds, not universal normal/abnormal diagnoses. **All example observations are synthetic, created for demonstrations and software checks; none are patient data.**

## How to use these benchmarks

Keep three separate fields: measurement validity, comparison with a named clinical reference, and task completion. A clinically slow but correctly measured result is valid. A fast result obtained using the wrong protocol is not comparable. Missing camera data do not mean poor patient performance.

Use labels such as `within_reference_band`, `below_reference_band`, `screen_positive`, `reference_not_applicable`, `completed`, `ended_early`, and `measurement_unavailable`. Do not translate all of these into a binary normal/abnormal indicator. Apply a reference only after checking age, source population, equipment, assistance, instructions, and timing definition. These references are not oncology-specific validation and do not validate automated scoring.

## 1. Five-times sit-to-stand

Protocol: [five-times sit-to-stand](five-times-sit-to-stand-protocol.md). Our timer stops at fifth seat contact.

[Bohannon's 2006 meta-analysis abstract](https://pubmed.ncbi.nlm.nih.gov/17037663/) reports these age-specific values above which performance can be considered worse than average:

| Age | Published comparison value | Direction |
| --- | ---: | --- |
| 60–69 years | 11.4 s | Longer is slower |
| 70–79 years | 12.6 s | Longer is slower |
| 80–89 years | 14.8 s | Longer is slower |

These are the abstract's comparison values, not a claim that each is a population mean or a disease cutoff. The pooled reference does not establish exact equivalence to our fifth-seat-contact implementation. **Keep automated clinical classification disabled until the clinical lead confirms protocol compatibility.** Do not copy the separate EWGSOP2 five-rise cutoff into this seated-finish protocol without checking its procedure.

| Synthetic input | Expected handling |
| --- | --- |
| Age 65; 10.0 s; five independent repetitions; fifth-seat endpoint | Valid completed example; numerically below the published 11.4 s comparison, but clinical category remains pending protocol match |
| Age 65; 16.0 s; otherwise same conditions | Valid slower example; numerically above 11.4 s; no diagnosis |
| Age 75; 12.6 s | Exactly at the published comparison value; the abstract's “exceeding” rule is not triggered |
| Three repetitions; stops at 9.0 s | Incomplete; retain 3 repetitions and elapsed time; completion time is missing, not 9.0 s or zero |
| Five repetitions in 10.0 s using armrests | Modified; suppress standard-reference comparison |

## 2. Timed Up and Go

Protocol: [TUG](timed-up-and-go-protocol.md). [CDC STEADI](https://www.cdc.gov/steadi/media/pdfs/STEADI-Assessment-TUG-508.pdf) uses **12 seconds or longer** as a fall-risk screening flag for older adults. Less than 12 seconds means this particular time threshold is not triggered; it does not establish absence of fall risk. Do not generalize the rule to all ages or disease groups. [RehabMeasures](https://www.sralab.org/rehabilitation-measures/timed-and-go) documents differing population-specific cutoffs.

| Synthetic input, older-adult screening context | Expected interpretation |
| --- | --- |
| 9.0 s; completed at normal pace | Below CDC time threshold; not a guarantee of normal balance |
| 11.9 s | Below threshold |
| 12.0 s | Screening flag triggered |
| 18.0 s | Screening flag triggered; slower completed result |
| Requires hands-on help before sitting | Assisted attempt; report assistance and suppress unqualified standard comparison |
| Tracking lost during turn; manual timing 14.0 s | Manual screening flag may be reported; automated time unavailable until verified |

## 3. Four-meter gait speed

Protocol: [four-meter gait speed](four-meter-gait-speed-protocol.md). Use the faster valid standing-start trial. Speed = 4 / seconds.

[EWGSOP2 consensus](https://doi.org/10.1093/ageing/afy169) identifies gait speed **at or below 0.8 m/s** as low physical performance within its older-adult sarcopenia assessment framework. For four meters, this corresponds to **5.0 seconds or longer**. Above 0.8 m/s is above this threshold, not universally normal; speed alone does not diagnose sarcopenia. Confirm intended population and protocol applicability before enabling the flag.

| Synthetic trial times | Selected result | Expected comparison when reference applies |
| --- | --- | --- |
| 4.2 s and 4.0 s | 4.0 s; 1.00 m/s | Above low-performance threshold |
| 5.2 s and 5.0 s | 5.0 s; 0.80 m/s | At threshold; low-performance flag |
| 8.4 s and 8.0 s | 8.0 s; 0.50 m/s | Below speed threshold; low-performance flag |
| 4.8 s and 5.3 s | 4.8 s; approximately 0.833 m/s | Above threshold; do not average the times |
| No valid trial | No speed | Unable/unavailable with reason, not zero m/s |

Classify using unrounded values; round only for display. Never divide by a missing, zero, or negative time. Walking-start times are a different protocol.

## 4. Two-minute step test

Protocol: [two-minute stepping](two-minute-step-test-protocol.md). Score is qualifying **right-knee raises**, with both knees meeting the anatomical target; do not double the count.

The [RehabMeasures normative tables](https://www.sralab.org/rehabilitation-measures/2-minute-step-test) report age- and sex-group percentiles. Below are their 25th–75th percentile bands. These describe the middle half of the reference distribution, not diagnostic normal ranges. Male/female labels reproduce the source's grouping; do not infer that grouping from a face image.

| Age | Male reference group: P25–P75 | Female reference group: P25–P75 |
| --- | ---: | ---: |
| 60–64 | 87–115 | 75–107 |
| 65–69 | 86–116 | 73–107 |
| 70–74 | 80–110 | 68–101 |
| 75–79 | 73–109 | 68–100 |
| 80–84 | 71–103 | 60–91 |
| 85–89 | 59–91 | 55–85 |
| 90–94 | 52–86 | 44–72 |

For display, counts below P25 are `below_reference_band`; endpoints are included in `within_reference_band`; counts above P75 are `above_reference_band`, not abnormal. This display convention is not a diagnostic classification. Do not extrapolate outside ages 60–94 or apply a group without appropriate reference selection. Support and target-height differences may limit comparability.

| Synthetic input | Expected interpretation |
| --- | --- |
| Age 72; female reference group; 84 qualifying right raises in 120 s | Within 68–101 band |
| Same reference; 50 qualifying right raises in 120 s | Below reference band; no diagnosis |
| Same reference; 68 raises | At lower boundary; within band |
| Same reference; 110 raises | Above band; not an adverse flag |
| 40 raises; terminated at 70 s | Incomplete; no full-duration comparison or extrapolation |
| 84 raises with a target lower than prescribed | Protocol deviation; suppress reference comparison |

## 5. Custom forward knee-lift balance

Protocol: [forward knee lift](custom-forward-knee-lift-balance.md). **No validated normal/abnormal benchmark has been established for this exact custom task.** Five seconds is the user-selected task target, not a clinical threshold. Do not import norms for other single-leg-stance protocols with different positions, duration, or assistance rules.

| Synthetic observation | Expected task label |
| --- | --- |
| Right knee lifted 5.0 s; left knee lifted 5.0 s; no support | Target completed on both sides; clinical classification `reference_not_applicable` |
| Right knee lifted 2.2 s before touchdown; left lifted 5.0 s | Right-lift attempt ended early; left-lift target completed |
| Right knee lifted 5.0 s while holding support | Supported variant; not unsupported target completion |
| Right knee lifted 4.9 s before touchdown | Ended early; do not round up to five-second completion |
| Feet occluded | Manual observation if available; automated measurement unavailable |

Identify both lifted and stance leg to avoid reversing laterality. Report each side separately. Do not infer a pathological asymmetry threshold from these examples.

## 6. Custom sideways leg-lift balance

Protocol: [sideways leg lift](custom-side-leg-lift-balance.md). **No validated normal/abnormal benchmark has been established for this exact custom task.** The five-second hold is an operational target. No lift-angle threshold is adopted because the user has not selected one.

| Synthetic observation | Expected task label |
| --- | --- |
| Each leg lifted sideways for 5.0 s without support | Target completed on both sides; clinical classification `reference_not_applicable` |
| Right lift 5.0 s; left lift 3.1 s then foot contact | Right-lift target completed; left-lift attempt ended early |
| Five seconds but knee lifted forward instead of sideways | Movement deviation; review, not a valid sideways-task completion |
| Five seconds with touch support | Supported variant |
| Estimated leg angle 18 degrees versus 30 degrees | Record exploratory estimate only; no angle-based pass/fail |

## Shared software and demonstration rules

- Preserve raw observations, selected protocol, reference source, population match, manual/automated origin, and review status.
- Use missing values plus a reason for unavailable results. If importing a legacy zero-second inability code, convert it to an inability status before comparisons.
- A tracking failure must not create a clinical abnormality flag. Physical inability is different from inability of the software to measure.
- Do not infer age or sex group from video to select references. Obtain appropriate study metadata or leave the comparison unavailable.
- Do not use the six synthetic example sets to claim model accuracy. They test display and decision rules; validation requires independent annotated observations.
- There is no validated combined score for this collection of tasks. Do not report an SPPB total from it.

## Scope and evidence limits

No side-by-side standing-balance protocol file is currently present, so this guide covers the four established protocols and two custom tasks actually in the folder. It does not add a new clinical protocol or change existing timing rules. Clinical-reference adoption and automated measurement validation remain pending. Treat the sources as context-specific references, not proof of treatment response or regulatory endpoint acceptance.
