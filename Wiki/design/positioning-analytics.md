# Positioning analytics stack: capture, on-device inference, decision layer, and the 5xSTS clinical data

**Status: plan requested on 2026-10-17; nothing on this page has run end to end.** The user asked for a plan covering the full stack of positioning analytics for a moving person: capture data with MediaPipe, run the models through ExecuTorch on the Snapdragon NPU, filter the system's observations through weighted evidence that includes the Vision-Jev decision heads, produce the data that doctors look for behind the five-times sit-to-stand test (5xSTS), and add a decision model. This page owns that end-to-end plan and the design of the decision layer. It builds on [the tracker tech stack](tech-stack.md), which owns the architecture and runtime tiers, and on [the 5xSTS capture and review design](5xsts-camera-assessment.md), which owns the consented recording and clinician review workflow. Status of each task lives in [the plan](../plan.md#workstream-j--positioning-analytics-and-decision-layer); the per-task specifications are in this page's [task section](#tasks-and-build-order) until they move to [the implementation briefs](implementation-briefs.md).

Clinical protocol, tolerance, and retention decisions stay with their owners: [SH-Q-015](5xsts-camera-assessment.md#sh-q-015--which-5xsts-protocol-and-adaptations-apply), [SH-Q-016](5xsts-camera-assessment.md#sh-q-016--which-camera-view-and-tolerances-are-supported), and [SH-Q-017](5xsts-camera-assessment.md#sh-q-017--how-long-is-recorded-evidence-kept). This page adds two Questions of its own at the end: which evidence sources may influence a displayed result, and which 5xSTS measurements the clinicians want in the record.

## Terms used on this page

- **Positioning analytics.** Measurements of where the body's landmarks are over time, turned into the phases, repetitions, timings, and quality events that a movement test needs. "Position" here means landmark position in the camera image, not GPS.
- **MediaPipe Pose Landmarker.** Google's pose model that returns 33 landmarks with visibility and presence scores. It runs in its own runtime, not ExecuTorch. In this plan it is the capture-time recorder, the labelling reference, and the perception fallback.
- **ExecuTorch and the NPU.** ExecuTorch is the PyTorch runtime that executes an exported `.pte` file on the device. The Snapdragon X Elite's neural processing unit (NPU, Hexagon HTP v73) is reached through the ExecuTorch Qualcomm backend (QNN). [The tech stack](tech-stack.md#runtime-on-the-snapdragon-laptop) explains the three runtime tiers; only Tier 2 uses the NPU.
- **Vision-Jev.** [Vision-Jev 0.8B](../references/models/index.md#vision-jev-08b) is a Qwen3.5-0.8B vision-language backbone with typed decision heads: Choice (pick an option), Noul (a yes/no probability), and Score (a value on an ordered scale). The team has run its Noul head on the laptop CPU in [the seated-image benchmark](../model-benchmark/README.md). "Filtering through Jev" on this page means asking its yes/no head a small number of questions about selected frames and treating the answers as weighted evidence, never as the timer or the counter.
- **Decision layer versus decision model.** The decision layer is the code that combines evidence from several sources into one typed outcome with a confidence. A decision model is one source inside it: the small trained window classifier, Vision-Jev, or a later model. The deterministic rules are also a source, and in the demonstration they are the authoritative one.

## The stack in five layers

```
L1 capture      camera (UVC, Femto Bolt RGB, phone) ──► frames + monotonic timestamps
                MediaPipe Pose Landmarker on the capture machine or in the browser
                ──► recordings: JSONL landmarks (+ consented video) under ignored data/
                      │
L2 inference    ExecuTorch .pte on the laptop
                  Tier 0  YOLO11n-pose, XNNPACK, CPU            (verified export)
                  Tier 2  RTMPose + window classifier, QNN, NPU  (with the Qualcomm engineer)
                ──► Keypoints (COCO-17, normalized, confidence)  [contract from brief C1]
                      │
L3 analytics    features per frame ─► causal filter ─► phase machine with hysteresis
                ─► rep events, per-repetition timings, quality events   (deterministic)
                      │
L4 decision     evidence items {source, value, weight, confidence}
                  rules (authoritative) · window classifier (ExecuTorch, NPU candidate)
                  · Vision-Jev Noul answers on selected frames (CPU, after the attempt)
                ─► typed decisions: attempt outcome, per-rep flags, QC status, agreement
                      │
L5 record       assessment record + evidence + review ─► Clinic view panels, JSON export
```

Each layer talks to the next through a fixed contract so that a layer can be replaced without changing the others. Layers 1 to 3 are the existing tracker plan ([briefs C1, D1, G1](implementation-briefs.md)); this page adds the feature set and filtering detail to Layer 3, defines Layer 4, and names the clinical data that Layer 5 must carry.

### Layer 1 · Capture data with MediaPipe

MediaPipe is the recorder because it is the most robust landmarker the team has and it works wherever a camera is: in x64 Python on the laptop (under emulation; MediaPipe Pose Full gave a median image call of 69 ms and emitted knees on 8 of 10 and full leg chains on 7 of 10 seated photographs in [the benchmark](../model-benchmark/README.md#observed-findings)), on a Mac, or in the browser through [the live page](https://secondhands-ai.github.io/SecondHands/live.html). Its 33 landmarks map to the 17 COCO joints that the rest of the stack uses; the mapping already exists in the browser page and brief C1 asks for it in Python.

What a recording contains, one JSON line per frame: `t` (monotonic milliseconds), `frame_id`, the 33 landmarks with x, y, z, visibility, and presence, the 17-joint COCO mapping, image size, and the model version. With explicit consent, the matching video or JPEG frames are saved beside it under the [5xSTS recording rules](5xsts-camera-assessment.md#data-record-retention-and-integration). Recordings serve four purposes: labelled clips for the window classifier, about 100 calibration frames for 8-bit quantization, a reference to check ExecuTorch keypoints against, and replay inputs for tests so that Layers 3 and 4 can be built without a camera.

MediaPipe is also the perception fallback when the ExecuTorch path fails on the laptop. That is a mixed runtime, which [the Compute summary](../hackathon-compute.md#unresolved-event-details) still lists as unconfirmed with the organizers; the demonstration should run the ExecuTorch path.

### Layer 2 · ExecuTorch on the NPU

The order of work is the one that earns evidence earliest and never blocks the demonstration:

1. **DeepLabV3 bundle** supplied by the hackathon ([SH-T-009](../plan.md#workstream-b--laptop-and-environments)): learn the installed runner, QNN libraries, and profiler procedure.
2. **Window classifier on the NPU** ([SH-T-053](../plan.md#workstream-g--data-validation-and-benchmarks)): the team's own model, a one-dimensional convolution or GRU over 1 to 2 seconds of keypoints, exported with the Qualcomm backend's 8-bit PT2E flow. Tiny operator set, so it is the most likely model to delegate fully. This is the first "ExecuTorch on the NPU" result the stack can claim.
3. **RTMPose on the NPU** ([SH-T-056](../plan.md#workstream-c--perception-and-the-npu)) through the Qualcomm engineer with [the handoff pack](../references/models/pose-candidates.md#handoff-pack-for-the-qualcomm-engineer). When it lands, the service swaps the pose backend behind the same `pose` message.
4. **YOLO11n-pose QNN attempt** only after the above, because its operator coverage on the Qualcomm backend is unknown.

Every NPU claim needs a profiler or ETDump trace showing which operators ran on the HTP and the warmed per-inference latency ([Compute evidence procedure](../hackathon-compute.md#compute-deployment-and-verification)). Vision-Jev is not an NPU candidate for this event: it is a 0.8-billion-parameter language backbone with adapters and no ExecuTorch recipe, and it runs on the laptop CPU at about 41 seconds per image for four questions (see Layer 4). Until something runs on the NPU, the honest statement is "ExecuTorch on the CPU", which Tier 0 already supports.

### Layer 3 · Positioning analytics

The features below extend [brief D1](implementation-briefs.md#d1--analysis-angles-rep-counter-scorers). All are computed from the COCO-17 keypoints in normalized image coordinates; distances are normalized by the torso length from the accepted seated reference unless metric depth is verified. Angles from one RGB camera are projected 2D angles, not anatomical joint angles.

| Feature | Definition | Used for |
| --- | --- | --- |
| Hip height | Hip-midpoint vertical position, normalized between the seated and standing references | Primary sit-to-stand signal from the front; rise and lower timing |
| Leg drop | Vertical hip-midpoint to knee-midpoint distance over torso length | Frontal sit/stand discrimination, as found in brief D1 |
| Knee and hip angles | Projected angles at each knee and hip, left and right | Secondary check; primary from a side view |
| Trunk lean | Shoulder-midpoint to hip-midpoint against vertical | Forward lean at seat-off; descriptive only |
| Arm position | Wrist and elbow positions relative to the shoulder-hip box, compared with the crossed-arm reference | Arms-leave-crossed-position flag; unknown when wrists are hidden |
| Symmetry | Left-right difference of knee angle and of ankle-hip vertical offset | Apparent asymmetry; never inferred weight bearing |
| Hip vertical velocity | First difference of filtered hip height per second | Peak rise velocity, movement onset, pauses |
| Sway | Hip-midpoint horizontal excursion while standing | Standing-endpoint stability, descriptive |
| Quality | Per-joint confidence, number of people, frame gaps, camera displacement | Quality events and unavailable intervals |

Filtering is causal so that live and replayed runs agree: an exponential smoother or a One Euro filter with a documented time constant, a minimum dwell time per phase, and separate entry and exit thresholds (hysteresis). Event time is the first qualifying frame of a sustained state, not the confirmation time. The clock never pauses on tracking loss ([adopted decision](../motionvitals-decision.md#adopted-without-a-vote)). Filter settings are experiment settings recorded with every result; they are not clinical tolerances.

The phase machine is `seated → rising → standing → lowering → seated`, counting a stand only after a confirmed seated state, with the attempt outcomes `COMPLETE`, `INCOMPLETE`, `INTERRUPTED`, and `INVALID` from [the team specification](../MotionVitals%20AI/TEAM_PROJECT_SPEC.md#assessment-rules). Per-repetition outputs are rise time, standing dwell, lowering time, cycle time, peak rise velocity, trunk lean at seat-off, and the endpoint differences from the references defined in [the capture design](5xsts-camera-assessment.md#record-interpretable-differences).

### Layer 4 · Decision layer: filtering through weighted evidence

The decision layer answers typed questions, each with a bounded set of outcomes: Was this a completed stand? Did the arms stay crossed through repetition three? Is the attempt valid? Is one person in frame? Each question collects **evidence items** and combines them:

```json
{"question": "arms_crossed", "rep": 3, "interval_ms": [8120, 9400],
 "evidence": [
   {"source": "rules", "value": 0.92, "weight": 1.0, "confidence": 0.88, "detail": "wrists inside torso box, 14 of 16 frames"},
   {"source": "classifier", "value": 0.81, "weight": 0.5, "confidence": 0.81, "model": "window-v1"},
   {"source": "jev", "value": 0.97, "weight": 0.0, "confidence": 0.97, "frame_id": 812, "latency_ms": 41341}
 ],
 "decision": "yes", "score": 0.92, "abstain": false,
 "rule_version": "5xsts-arms-v1", "weights_version": "demo-2026-10-18"}
```

Rules for the combination:

- **The rules are authoritative for count and time in the demonstration.** A classifier or Vision-Jev answer can add a flag or an agreement indicator; it cannot change the repetition count or the completion time. This keeps the demonstration independent of models that may not finish.
- **Weights live in the protocol JSON**, versioned, editable from the Clinic view's threshold editor, and recorded in every result. A weight of zero means the source is displayed for comparison and never influences the decision.
- **Missing evidence means unknown, not no.** Hidden wrists give an abstention on the arm question, which becomes a quality event, exactly as [the capture design](5xsts-camera-assessment.md#record-interpretable-differences) requires.
- **Every decision carries its evidence** so the clinician review panel can show why a flag was raised and what each source said.

**Vision-Jev's role.** The benchmark ran Vision-Jev's released Noul head in native ARM64 PyTorch on the laptop CPU: ten images, four yes/no questions each, a median image call of 41.3 seconds (range 33.9 to 52.8 seconds; [results](../model-benchmark/results.json)), about ten seconds per question. It answered yes to all 40 part questions, including legs that were cropped out of the photograph, which shows that its released calibration cannot be trusted on this material without validation. Two consequences for the plan: Jev runs **after** the attempt on a handful of selected frames (the two accepted reference snapshots and up to five endpoint frames, at most about four questions each, which is a few minutes of CPU in the background), its answers arrive as a **derived revision** of the record, and its **default weight is zero** until an evaluation on clinician-labelled frames shows it adds something. [SH-Q-018](#sh-q-018--which-evidence-sources-may-influence-a-displayed-result) puts that default to the team. JEVision 0.8B is faster (median 18.3 seconds per image) and is a separate project; it is a second candidate for the same slot, not a substitute selected here.

**The window classifier's role.** It is the live decision model: it labels exercise and phase over a sliding window, emits `rep_event` messages with `source: "classifier"`, and the Clinic view shows its agreement with the rules. It is also the first NPU candidate (Layer 2). Its outputs enter the decision layer with a non-zero weight only on flags, never on count or time, until held-out agreement is recorded.

### Layer 5 · The data doctors look for behind the 5xSTS

The measurement list below combines [the clinical performance library](../MotionVitals%20AI/clinical-performance-library.md#what-the-camera-should-measure), [the capture design's interpretable differences](5xsts-camera-assessment.md#record-interpretable-differences), and [the team specification's record](../MotionVitals%20AI/TEAM_PROJECT_SPEC.md#minimum-assessment-record). "Established" means the measurement is an output of the published test; "exploratory" means a camera-derived extra whose clinical meaning is not shown. Clinicians confirm, cut, or extend this list under [SH-Q-019](#sh-q-019--which-5xsts-measurements-go-into-the-record-and-the-review-view).

| Priority | Measurement | Kind | Source layer | How the doctor sees it |
| --- | --- | --- | --- | --- |
| Essential | Completed stand count (five expected) | Established | L3 rules | Repetition table, event strip |
| Essential | Completion time, start cue to fifth confirmed stand | Established | L3 rules | Result header, with the automatic-versus-reviewed label |
| Essential | Attempt outcome and reason: complete, incomplete, interrupted, invalid | Established | L4 | Result header; a null time with a reason, never zero |
| High | Per-repetition rise time and lowering time | Exploratory | L3 | Repetition table and chart lanes |
| High | Slowing across repetitions: first versus last rise time, trend | Exploratory | L3 | Chart with per-rep markers; descriptive, no fatigue claim |
| High | Pauses and standing dwell per repetition | Exploratory | L3 | Event timeline |
| High | Arms stayed crossed; departures with frames | Exploratory | L4 | Timeline flags linked to the frame and the reference snapshot |
| High | Measurement quality: tracking loss, occlusion, several people, camera moved, frame gaps | Quality | L3 + L4 | Separate quality lane; unavailable intervals shown as gaps |
| Medium | Peak hip vertical velocity per rise | Exploratory | L3 | Chart |
| Medium | Trunk lean at seat-off and at standing | Exploratory | L3 | Chart with phase bands; view-dependent |
| Medium | Left-right asymmetry of knee angle and ankle-hip offset | Exploratory | L3 | Repetition table; apparent asymmetry only |
| Medium | Variability across repetitions (coefficient of variation of cycle time) | Exploratory | L3 | Summary line |
| Medium | Standing endpoint sway | Exploratory | L3 | Chart |
| Medium | Endpoint differences from the seated and standing references | Exploratory | L3 + L4 | Reference comparison panel |
| Context | Protocol identifier and version, chair height, footwear, aids, adapted-trial label, camera placement | Established setup | L5 record | Review and report panel |
| Context | Published reference beside the result, for example the EWGSOP2 cut-off of more than 15 seconds for five rises | Reference, not a pass mark | L5 | Shown as a labelled reference with its population; no diagnosis |
| Context | Prior-visit baseline comparison, same protocol only | Established use | L5 | Progress view |
| Provenance | Model, runtime, backend, software and protocol versions, filter and weight settings, inference latency, live or recorded input | Required | L2 to L5 | Report footer and JSON export |

Routine sessions store derived measurements; video and snapshots are stored only under the consented 5xSTS recording mode. Everything on this list is screening or decision support for a clinician, never a diagnosis.

## Contracts this plan extends

The three WebSocket messages `pose`, `rep_event`, and `session_summary` keep their names and fields ([contract](tech-stack.md#service-and-interface-contract)). Proposed extensions, additive only:

- `pose` gains an optional `features` object with the Layer 3 values for the frame.
- `rep_event` keeps `source` with the values `rules`, `classifier`, and `jev`, and gains an optional `evidence` list in the shape above.
- `session_summary` gains `decisions` (the typed outcomes with scores), `quality` (the quality events), and `per_rep` (the per-repetition metrics).
- The assessment record from [the team specification](../MotionVitals%20AI/TEAM_PROJECT_SPEC.md#minimum-assessment-record) gains `evidence`, `weights_version`, and `derived_revisions` so a later Jev pass links to the original attempt without overwriting it.

## Tasks and build order

The identifiers below are allocated in [the plan](../plan.md#workstream-j--positioning-analytics-and-decision-layer), which owns their status. Each task can start from a fresh checkout; the first three need no camera and no laptop. Dependencies: SH-T-078 and SH-T-079 first and in parallel; SH-T-080 after SH-T-078; SH-T-081 after SH-T-080; SH-T-083 after SH-T-079 and the laptop environment; SH-T-084 after SH-T-080; SH-T-085 last, with clinician labels from SH-T-082.

### SH-T-078 · Feature set and causal filtering

Extend brief D1 with `analysis/features.py` (the Layer 3 table), `analysis/filters.py` (exponential and One Euro filters with recorded settings), and per-repetition metrics in `analysis/session.py`. Tests use synthetic traces: a clean cycle gives one stand with plausible rise and lower times; a one-frame glitch is removed; hidden wrists give an arm abstention; left-right symmetry of a mirrored trace is 100 percent. `just replay-keypoints file.jsonl --protocol 5xsts` prints events and the per-repetition table. Out of scope: learning anything from data.

### SH-T-079 · MediaPipe Pose recorder and replay files

Implement `perception/mediapipe_pose.py` for real (brief C1 allows a stub) and `secondhands/tools/record.py` behind `just record-keypoints` for a webcam or a video file, writing the Layer 1 JSONL and optional consented frames under ignored `data/`. Add a `just download-mediapipe-models` entry for the Pose Landmarker bundle through the existing checked-download path. Acceptance: a recording from a public exercise clip replays through SH-T-078 without a camera; the COCO mapping matches the browser page's mapping on a saved frame. Out of scope: the laptop (the recorder runs on any machine with x64 Python or a Mac).

### SH-T-080 · Decision layer with weighted evidence

Create `decisions/evidence.py` (the evidence item and typed-decision dataclasses, combination with abstention) and `decisions/attempt.py` (the attempt-outcome state machine and the standard flags: stand confirmed, arms crossed, one person, valid attempt). Weights and their version come from the protocol JSON of brief D2 and from Clinic-view overrides. Tests: rules alone reproduce the D1 count and time exactly; a zero-weight source never changes a decision; missing evidence abstains; every decision serializes with its evidence. Out of scope: any model.

### SH-T-081 · Vision-Jev adapter on selected frames

Reuse the benchmark adapter in `experiments/seated_benchmark_hf.py` as `decisions/jev.py`: load the pinned Vision-Jev release, ask up to four 5xSTS questions per selected frame (arms crossed over the chest, fully standing, seated on the chair, exactly one person), return Noul probabilities as evidence items with `weight` from the protocol (default zero), run after the attempt in a background job bounded to the reference snapshots plus at most five endpoint frames, and write a derived revision. Record per-question latency, memory, and the model revision. Acceptance: the adapter runs on the ten benchmark images with the recorded answers reproduced; a session with Jev disabled is unchanged. Out of scope: NPU execution, recalibration.

### SH-T-082 · Confirm the 5xSTS clinical data set with the clinicians

Resolve [SH-Q-019](#sh-q-019--which-5xsts-measurements-go-into-the-record-and-the-review-view): the clinicians mark each row of the Layer 5 table as required, optional, or dropped for the demonstration, name the reference values they want displayed and with which population label, and state what a doctor must see first. Record the answer on this page and transcribe the required rows into the 5xSTS protocol JSON. Depends on [SH-T-073](../plan.md#workstream-a--clinical-protocols) for the protocol choice.

### SH-T-083 · NPU delegation evidence for the window classifier

After SH-T-053 trains the classifier, export it with the Qualcomm backend (`QcomChipset.SC8380XP`, 8-bit PT2E, calibration windows from SH-T-079 recordings), run it through the native runner on the laptop, and capture the profiler or ETDump trace, the operators that fell back to the CPU, and the warmed latency. Record the result on [the experiments page](../experiments-before-saturday.md) and in [the pose candidates page](../references/models/pose-candidates.md). This is the Layer 2 step 2 evidence; RTMPose remains [SH-T-056](../plan.md#workstream-c--perception-and-the-npu).

### SH-T-084 · Assessment record, export, and Clinic panels for the positioning data

Extend brief E1's storage and export with the Layer 5 rows, the evidence lists, and derived revisions; extend brief F1's Clinic view with the repetition table, the quality lane, and the evidence popover for each flag, following the panels in [the capture design](5xsts-camera-assessment.md#synchronized-views-for-the-doctor). The existing [clinician HTML prototype](../../docs/5xsts/clinician.html) shows the intended layout with synthetic signals; this task feeds it, or its React successor, with real analysis output from a replayed recording. Acceptance: an exported JSON reloads and matches the displayed result; a flag opens its evidence.

### SH-T-085 · Validate the decision layer on held-out clips

Apply [the evidence bar](../motionvitals-decision.md#adopted-without-a-vote): ten held-out clips with independent annotation of count, cue and fifth-stand times, endpoints, and arm departures. Report exact-count agreement, timing error with its denominator, false and missed flags per source (rules, classifier, Jev), abstention share, and the agreement between sources. Only then may a non-zero weight for the classifier or Jev be proposed under SH-Q-018. Out of scope: clinical validation.

## Evidence and limits

The subsequent 2026-10-18 [connected application observation](5xsts-camera-assessment.md#connected-application-observation) records the implemented subset: camera/replay adapters, reference-relative hip height and leg geometry, deterministic five-stand timing, quality gaps, saved records, and linked React review. Rules remain authoritative. The complete feature set and weighted auxiliary-model decision layer described on this page are still proposed; this build does not validate the window classifier, Vision-Jev flags, NPU execution, or clinical interpretations.

Verified before this page was written: the YOLO11n-pose ExecuTorch export matches PyTorch on the CPU ([observation](../experiments-before-saturday.md#yolo-pose-executorch-export-observation)); MediaPipe Pose Full, PoseNet, Vision-Jev, and JEVision ran on the laptop CPU in the seated-image benchmark with the latencies quoted above ([benchmark](../model-benchmark/README.md)); the clinician and patient HTML prototypes capture and review with synthetic analysis ([prototype observation](5xsts-camera-assessment.md#html-prototype-observation)). Not verified: any SecondHands code on the laptop, any NPU delegation, the window classifier, Vision-Jev's answers on exercise frames, the feature set on real recordings, and every clinical interpretation. The latencies are single-image CPU calls, not sustained-session measurements.

## Questions

### SH-Q-018 — Which evidence sources may influence a displayed result?

**Open — team decision with an engineering precondition. Context:** [Layer 4](#layer-4--decision-layer-filtering-through-weighted-evidence) combines rules, the window classifier, and Vision-Jev through versioned weights. The rules alone are verified logic over keypoints; the classifier does not exist yet ([SH-T-053](../plan.md#workstream-g--data-validation-and-benchmarks)); Vision-Jev's benchmark answers were uniformly yes and each image call took about 41 seconds on the laptop CPU ([benchmark](../model-benchmark/README.md#observed-findings)). The user asked for filtering through Jev's weights; the question is what weight those answers carry in what the doctor sees, and when.

**Options and examples:**

- **Rules only for every displayed decision; classifier and Jev shown as comparison columns with weight zero (recommended for the demonstration).** Example: the arms-crossed flag in repetition three comes from the wrist rule; the Clinic view shows "classifier agrees, Jev agrees" beside it without either changing the flag.
- **Rules plus the classifier with a non-zero weight on flags only, after SH-T-085 reports agreement.** Example: a flag needs the rule score and the classifier score to agree before it is shown as confirmed; disagreement shows as "review".
- **Rules, classifier, and Jev all weighted, Jev after the attempt as a derived revision.** Example: the doctor opens the record a few minutes later and sees the Jev revision raising an arm-position flag the rules missed. This needs Jev validated on exercise frames and the retention of the frames it was asked about.

**Criteria and next step:** the demonstration shows only what has run and what can be explained from its evidence; count and time stay with the rules in every option; a source gets weight only after held-out agreement is recorded; CPU time after an attempt must not delay the live result. Record the answer here, set the weights version in the protocol JSON, and check the linked task in [the plan](../plan.md#workstream-j--positioning-analytics-and-decision-layer).

### SH-Q-019 — Which 5xSTS measurements go into the record and the review view?

**Open — clinician decision. Context:** [Layer 5](#layer-5--the-data-doctors-look-for-behind-the-5xsts) lists the essential, exploratory, quality, context, and provenance measurements that the stack can produce from one RGB camera. The user asked for the data doctors look for behind the 5xSTS. The clinical sources agree on count and completion time as the established outputs; everything else is exploratory, and more rows mean more validation, more screen space, and more ways to mislead. The protocol choice itself is [SH-Q-015](5xsts-camera-assessment.md#sh-q-015--which-5xsts-protocol-and-adaptations-apply); the supported view and tolerances are [SH-Q-016](5xsts-camera-assessment.md#sh-q-016--which-camera-view-and-tolerances-are-supported).

**Options and examples:**

- **Essential rows only, plus quality and provenance.** Example: the doctor sees count, time, outcome, the quality lane, and the versions; the per-repetition table is hidden.
- **Essential plus the high-priority rows (per-repetition times, slowing, pauses, arm departures).** Example: the repetition table and the timeline flags are on by default, the medium rows are behind a toggle.
- **The full table.** Example: all rows on the Clinic view, each labelled established or exploratory, with the published reference values beside the result.

**Criteria and next step:** what a clinician would act on in a supervised assessment; what can be validated against a stopwatch and an observer by Sunday; the population label and wording of any displayed reference value; screen priority for the first glance. Clinicians answer under [SH-T-082](../plan.md#workstream-j--positioning-analytics-and-decision-layer); record the answer here and transcribe the required rows into the protocol JSON.
