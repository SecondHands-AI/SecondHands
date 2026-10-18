# MotionVitals AI — presentation and 1 PM readiness

Prepared 17 October 2026. Status: working draft based on the user's selected demonstration battery and existing project documents. The attached organizer-conversation notes could not be read because of an access restriction, even after an approved retry. No new organizer requirements have been inferred from that attachment.

Deadline: ready by **1:00 PM Pacific on the intended presentation day**. The user specified the time but not the date. Confirm the date, submission cutoff, presentation duration, and permitted fallback before treating this as the final event plan. The timetable below is a proposed internal preparation schedule, not an organizer schedule.

## Presentation objective

Show how a supervised physical-function assessment becomes a locally processed, reviewable measurement. Lead with the research coordinator's workflow: instructions, capture, measurement, quality review, and export. Describe the sponsor/CRO business case as a hypothesis requiring validation, not an existing sale or proven cost saving.

The recorded judging weights emphasize use case and impact (40 points), technical implementation (25), on-device AI and efficiency (15), deployment and documentation (10), and presentation and demonstration (10). These weights come from the [existing judging-criteria record](../hackathon/judging-criteria.md), not the inaccessible new attachment.

## Selected demonstration scope

The user selected the following five tasks in this conversation. Selection establishes presentation scope; it does not establish that all tasks are implemented or clinically validated.

| Task | Intended measurement | Demonstration value | Readiness constraint |
| --- | --- | --- | --- |
| Five-times sit-to-stand | Time for five stand–sit repetitions | Repetition detection, movement phases, timing | Primary live-demo candidate; use the selected fifth-seat-contact endpoint |
| Side-by-side standing balance | Feet-together hold, up to 10 seconds | Hold timing and observable interruptions | Verify visibility of both feet; do not imply validated sway or support detection |
| Two-minute step test | Qualifying knee raises under the chosen protocol | Knee tracking, target-height checks, counting | Clinician must specify target height, counting side, support rules, and stopping rules |
| Four-meter gait speed | Time and speed in meters/second | Course calibration and crossing-event detection | Verify the four-meter course, feet visibility, and start/finish definitions |
| Timed Up and Go | Time to stand, walk three meters, turn, return, and sit | Multi-stage movement recognition | Face is intermittently invisible; scoring must tolerate or explicitly flag those gaps |

This is a **custom demonstration battery**, not a complete SPPB. Do not present the five tasks as five working features unless each has been demonstrated. Keep one reliable end-to-end assessment as the live presentation core; show other verified tasks only if time permits. Label the rest as planned capabilities.

## Five-part presentation

| Part | Presenter action | Evidence to show |
| --- | --- | --- |
| 1. Problem and user | Explain why a coordinator needs more than a final stopwatch number | One concrete supervised research-visit workflow |
| 2. Live assessment | Identify live camera, recorded input with live inference, or prerecorded output; show 5xSTS | Actual overlay, detected repetitions, timer, and completion status |
| 3. Review and failure | Open the result and demonstrate one tracking interruption | Export matching the displayed result; explicit incomplete/unreliable status for a failed attempt |
| 4. Device evidence | Explain where inference runs and what was measured | Actual hardware, model/runtime/backend, measured latency and offline behavior if tested |
| 5. Business case and next step | Identify coordinator, sponsor/CRO buyer, and proposed validation partner | A scoped pilot measuring agreement, unusable-attempt rate, staff time, and review burden |

Use the [five-slide demo pitch](MotionVitals_Demo_Pitch.md) and [presentation guidance](04_HACKATHON_PITCH.md) as starting points. Keep the longer clinical background for questions. Do not attempt all five tests live merely to demonstrate breadth: the step test alone takes two minutes.

### Timing mismatch to resolve before rehearsal

The [5xSTS administration protocol](Protocols/five-times-sit-to-stand-protocol.md) ends at buttocks contact after the fifth stand. The current demo deck describes a fifth-stand endpoint. Align the slides, software, spoken instructions, reference annotations, and exported protocol identifier with the selected **fifth-seat-contact** protocol before presenting results. A different protocol must be explicitly named and must not silently reuse these reference values.

## Proposed schedule working backward from 1 PM

Suggested owners are roles, not confirmed assignments. Live completion status belongs in the [project plan](../plan.md#presentation-readiness-by-1-pm).

| By | Suggested owner | Required deliverable |
| --- | --- | --- |
| 10:30 AM | Presentation lead and technical lead | Confirm organizer requirements, assign roles, select the primary demo, and distinguish working versus planned tests |
| 11:00 AM | Clinical/protocol lead and application lead | Align the 5xSTS endpoint and instructions; confirm volunteer readiness, chair, camera framing, and stopping rules |
| 11:30 AM | Application and runtime leads | Complete one assessment through review and export on the intended device; record actual backend and observed failures |
| Noon | Evaluation lead | Compare available attempts with independent manual counts/timing, include failures, and prepare a labeled backup run |
| 12:20 PM | Presentation lead | Finish five slides with actual evidence and honest pending labels; prepare repository and submission links |
| 12:40 PM | Whole team | Rehearse to the confirmed presentation duration, including a deliberate tracking-loss example and fallback transition |
| 12:50 PM | Technical and presentation leads | Freeze presentation assets; verify display, power, camera, local backup, and submission requirements |
| 1:00 PM | Presentation lead | Presentation-ready package available; submit if this is the confirmed submission deadline |

If less time remains, prioritize one working assessment, a matching export, a clearly labeled backup, and accurate slides. Defer optional test modules and visual polish before removing evidence or hiding failures.

## Minimum evidence and fallback

Record the actual device, input source, model version, runtime, and backend. Do not claim NPU execution from a model export alone. Report latency only with the measurement definition, sample count, input resolution, and warm-up conditions. If offline operation has not been demonstrated, label it unverified.

For the primary assessment, retain the manual reference, automated count/time, completion status, and failure reason for every evaluated attempt. Keep deliberate fault cases separate from ordinary attempts. This is an engineering demonstration, not a clinical validation study.

Prepare one authorized, locally stored backup recording of an actual run. Identify it clearly when used. Do not put identifiable participant footage or private calibration data into the public repository. If device execution fails, show the labeled backup and state which execution claim remains unverified; confirm whether that fallback satisfies event rules.

Facial visibility is an input-quality requirement, not evidence that expressions measure pain, fatigue, treatment response, or disease severity. Keep any facial outputs exploratory and separate from established test scores.

## Ready-to-present package

The package comprises the final slides, launch instructions, selected protocol, working assessment or labeled fallback, matching result export, compact evidence table, known limitations, repository link, and required submission fields. Keep credentials and private participant details out of these artifacts. Commit only reviewed, relevant files; a successful push is not proof of event submission.

## Source and approval limits

This draft incorporates the user's five-test selection and request for a 1 PM preparation document. It draws presentation structure from the linked local pitch documents and judging weights from the existing Wiki record. It does not modify the project specification, establish clinician sign-off, assign team members, or claim completed implementation. The organizer attachment has not been incorporated; paste or provide an accessible copy before finalizing event-specific instructions.
