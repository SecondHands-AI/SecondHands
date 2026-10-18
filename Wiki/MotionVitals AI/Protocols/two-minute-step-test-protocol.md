# Two-Minute Step Test: Administration Instructions

Benchmarks: [age- and sex-group percentile bands and synthetic examples](BENCHMARKS_AND_EXAMPLE_DATA.md#4-two-minute-step-test).

Status: draft for supervised administration. This is marching in place, not stepping onto a platform. Automated scoring requires verification.

## Purpose and equipment

Assess functional aerobic endurance. Prepare a timer, measuring tape, target marker, optional tally counter, and stable support on a clear, nonslip floor. This is not a direct measurement of oxygen uptake.

## Setup and participant instructions

Set the knee-height target halfway between the kneecap midpoint and top of the iliac crest. Mark this height visibly. A clinician should locate the landmarks. Document target height above the floor in centimeters.

Provide prior-day familiarization when feasible, then demonstrate and allow brief practice on test day. Record any departure from this preparation.

Adapted script:

> On “Go,” march here for two minutes, beginning with your right leg. Alternate legs and lift each knee to this marker. Complete as many correct steps as you safely can without running. You may rest, but the clock keeps going. Tell me if you feel unwell.

## Administration and scoring

1. Start the timer on “Go.”
2. Observe both knees reaching the target; tally only qualifying **right-knee raises**.
3. At 60 seconds announce one minute remaining; at 90 seconds announce 30 seconds remaining.
4. If height cannot be maintained, pause stepping until form recovers; the timer continues. One-hand balance support is permitted; document it.
5. End at 120 seconds. Record the right-knee count, without doubling it.
6. If safe, supervise approximately one minute of slow walking afterward.

Procedure source: [PhenX — 2-Minute Step-in-Place](https://www.phenxtoolkit.org/protocols/view/150202). [RehabMeasures](https://www.sralab.org/rehabilitation-measures/2-minute-step-test) also describes the anatomical target, right-knee scoring, and touch-hold support.

## Safety and incomplete attempts

The assessor should confirm readiness and prescribed activity restrictions before testing, remain close enough to guard, and stop for a participant request, loss of balance requiring help, new pain, dizziness, chest discomfort, or marked breathlessness. These are clinical safety precautions accompanying the measurement procedure. Do not ask a symptomatic participant to continue for a better count or perform the walking cooldown if unsafe.

Distinguish a voluntary rest within the timed window from early termination for safety. Preserve an early-stop count with actual elapsed time and reason; do not label it a completed two-minute result. Record hands-on assistance separately from permitted touch support. Use the same support arrangement at follow-up when clinically appropriate.

## Recording form

| Field | Record |
| --- | --- |
| Date and assessor | |
| Footwear and support arrangement | |
| Measured target height above floor | ___ cm |
| Familiarization/practice and deviations | |
| Qualifying right-knee raises | ___ |
| Status | Completed / completed with rests / stopped early / not attempted |
| Elapsed time if stopped early | ___ seconds |
| Rest periods, support, assistance, symptoms | |
| Reason for termination or protocol deviation | |
| Manual result | |
| Camera result and reviewer status | |

## MotionVitals camera setup

Proposed implementation: record continuously with a fixed camera showing both knees, feet, target reference, and any support. Verify that the physical target and tracked knees are represented in the same calibrated coordinate system. Do not silently replace the iliac crest with the model's hip-joint estimate.

Maintain anatomical right/left identity even when a preview is mirrored. One right-leg raise must generate only one event; multiple frames above target are not additional repetitions. Track left-leg height to identify invalid alternating form, while keeping the reported score right-sided. Any proposed algorithm for accepting or rejecting cycles needs clinician review and comparison with manual scoring before use.

Mark uncertain or occluded events for review instead of filling them with assumed counts. Keep manual and automated outputs separate, preserve rests and early-stop status, and use elapsed wall-clock time rather than pausing the timer when tracking is lost. Facial visibility must be tested at the chosen full-body framing; facial outputs are not part of the established step-test score.
