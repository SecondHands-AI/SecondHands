# SecondHands plan

- [ ] Reconcile the user's latest 5xSTS endpoint direction (finish at the fifth fully completed stand) with [the saved fifth-seat-contact protocol](MotionVitals%20AI/Protocols/five-times-sit-to-stand-protocol.md) and [benchmark compatibility notes](MotionVitals%20AI/Protocols/BENCHMARKS_AND_EXAMPLE_DATA.md#1-five-times-sit-to-stand), then version the change and align scoring, slides, and exports. Do not pool results across endpoints.

## Presentation readiness by 1 PM

Working checklist for the user-requested deadline; [presentation brief](MotionVitals%20AI/PRESENTATION_AND_1PM_READINESS.md) owns the proposed schedule, evidence requirements, and source limitations. Deadline date and organizer instructions remain unconfirmed because the new attachment was inaccessible.

- [ ] Obtain the organizer notes and confirm deadline date, presentation length, submission requirements, and permitted fallback.
- [ ] Assign presentation, clinical/protocol, application, runtime, and evaluation roles; identify implemented versus planned tasks.
- [ ] Align 5xSTS slides, software, manual reference, and export with the reconciled timing endpoint once the endpoint task above is resolved.
- [ ] Verify one end-to-end assessment and matching export on the presentation device.
- [ ] Assemble measured device/runtime evidence and manual-reference comparisons, including failures.
- [ ] Prepare a labeled backup and tracking-loss example; keep private recordings outside public Git.
- [ ] Finish the five-part presentation and rehearse within the confirmed duration.
- [ ] Freeze assets, review publishable files, commit/push, and complete the confirmed event submission by the required cutoff.

**Updated 2026-10-18.** This is the single task tracker. The project is the on-device movement assessment tracker confirmed by the user on 2026-10-17; the assistive-control work that came first is kept at the end as the previous idea and as a reusable extension. Checked tasks have evidence; unchecked tasks are open work or marked proposals. Every engineering task below has a self-contained specification in [the implementation briefs](design/implementation-briefs.md) so a teammate or a coding agent can pick it up from a fresh checkout.

**Current position.** Verified: YOLO11n-pose exports to ExecuTorch 1.5.1 and matches PyTorch on the CPU; the React/Bun dashboard, the MediaPipe recognition, and the trigger engine run on the Mac; a local depth bridge captured Femto Bolt depth on the laptop; the laptop is on Tailscale. Verified on the laptop on 2026-10-17: the Tier 0 environment, the test suite, both ExecuTorch smoke checks, and the dashboard servers over Tailscale ([observation](experiments-before-saturday.md#tier-0-on-the-snapdragon-laptop-observation)). Not yet verified: a live camera run on the laptop, a camera choice, a protocol from the clinicians, the analysis engine, the tracker service and views, the NPU. Public prototypes and reference pages: [secondhands-ai.github.io/SecondHands](https://secondhands-ai.github.io/SecondHands/).

## Launch plan: submission at noon, 18 October

**Written 2026-10-18 00:10 Pacific by the steward after the team chat sync.** The project form must be submitted by **12:00 Pacific on 18 October**; saving a draft is not submission. Judging is 100 points: use case and impact 40, technical implementation 25, on-device AI and efficiency 15, deployment and documentation 10, presentation and demonstration 10 ([criteria](hackathon/judging-criteria.md)). The plan below optimises for the first three. Everything else in this page remains the task list; this section is the order for the next twelve hours.

**Positioning, settled.** MotionVitals: a digital functional assessment platform for clinical trials, five-times sit-to-stand (5xSTS) as the one live test, sarcopenia and cancer cachexia as the lead indications, per the clinical lead's package and the team chat. The other four tests (side-by-side balance, two-minute step, four-metre gait speed, timed up and go) appear on one roadmap slide only. Field sobriety, skin screening, and the generic fitness framing are out of the pitch.

**Models, settled.** Pose: YOLO11n-pose through ExecuTorch XNNPACK on the CPU, verified on the laptop at 84.4 ms per frame ([observation](experiments-before-saturday.md#tier-0-on-the-snapdragon-laptop-observation)). Count and time: rules (the leg-drop state machine) are authoritative. NPU: the laptop already holds a working ExecuTorch QNN toolchain that lowered a small classifier to the Hexagon NPU at 1.4 ms ([recipe](../experiments/qnn/README.md)); the "System 1" model is a small phase classifier (seated, rising, standing, sitting, invalid) over a two-second window of normalised keypoints, trained from rule labels on the two team recordings, exported with that recipe, and shown beside the rules as "NPU classifier agrees on N of 5 reps". RTMPose-t through the same recipe is a bonus with a hard stop at 06:00. No vision-language model and no weighted decision layer in the demonstration.

| When (Pacific) | Who | Deliverable | Task |
| --- | --- | --- | --- |
| 00:00–02:00 | Steward + coding agent | Perception module on the YOLO `.pte` and the 5xSTS analysis (phases, count, total time, per-rep transition times, quality status); replay on the two recordings counts five within 0.5 s | SH-T-060, SH-T-052 |
| 00:00–02:00 | Jacqueline | Tracker session in the service, the three WebSocket messages, SQLite record, Home and Clinic views, built on her Mac against the contracts | SH-T-063, SH-T-062, SH-T-054 |
| 00:00–02:00 | David | Resource stream (CPU, memory, NPU if readable) on the existing API and a small gauge in the Clinic view; then the two slides | SH-T-088 |
| 00:00–01:00 | Kate | Push the six protocol files and the presentation brief her branch links; the assessment record fields in plain words | SH-T-082 |
| 02:00–04:00 | Steward | System 1 phase classifier: dataset from rule labels, train, export with the QNN recipe, run on the NPU, record ms and agreement | SH-T-089 |
| 04:00–06:00 | Whoever is awake | RTMPose-t QNN export attempt; stop at 06:00 whatever the state | SH-T-056 |
| 06:00–08:00 | Everyone | Merge pull requests; live run on the laptop camera with fps, latency, memory; one measured test per camera, pick the cleanest count | SH-T-051, SH-T-049 |
| 08:00–09:30 | Team | Three dress runs of the full flow; fix only what breaks it; **code freeze 09:30** | SH-T-015 |
| 09:30–11:00 | Kate, Camilo, steward | Four-minute video: problem 40 s, live demo 2 min, Qualcomm and ExecuTorch 55 s with the measured table, close 25 s; backup screen capture of the full flow | SH-T-015 |
| 09:30–11:00 | David | Public submission repository: a filtered copy without the recordings and screenshots, README with the pitch, the numbers table, and the run commands; `main` here is not rewritten | SH-T-090 |
| 11:00–11:30 | Steward | Submission form: description, technologies, team, video, repository link, and the submit button | SH-T-091 |
| 11:30–12:00 | | Buffer | |

**The numbers table** the video and the README carry, filled as results land: pose model latency on the laptop CPU; phase classifier latency on the NPU; RTMPose on the NPU if it lands; live frames per second and memory; rep count and timing error against a stopwatch over the dress runs.

**Laptop rules for tonight.** One account, the steward's, reached with your own SSH key; the tools are installed per account, so a second account sees no Python. Build on your Mac, let the steward run your branch on the laptop. Stop any server you start over SSH. The extra SSH account and the tailnet invite link mentioned in the chat are to be disabled or revoked after the event; none of those values belong in this repository.

- [ ] **SH-T-088 — Resource stream and gauge.** CPU, memory, and NPU utilisation if readable, over the existing WebSocket; gauge in the Clinic view. Owner: David.
- [ ] **SH-T-089 — System 1 phase classifier on the NPU.** Dataset from rule labels on the two recordings plus synthetic traces, small MLP, export with [the QNN recipe](../experiments/qnn/README.md), run through the native runner, record latency and agreement with the rules. Owner: steward. Status 2026-10-18: wired into the live tracker on branch `vp/classifier-live` (not merged): `classifier` messages beside the rules for `5xsts` and `cs-30`, agreement and median ms in the stored summary and export, a Clinic panel, CPU (XNNPACK) by default and the NPU via `SECONDHANDS_PHASE_CLASSIFIER_BACKEND=qnn`, see [the runbook](runbooks/mac-and-snapdragon-development.md#run-the-system-1-phase-classifier-in-the-tracker). Open: a run on the laptop NPU with its latency and agreement recorded.
- [ ] **SH-T-090 — Public submission repository.** Filtered copy without `videos/`, `output/` recordings, and screenshots; README with pitch, numbers, and run commands. Owner: David.
- [ ] **SH-T-091 — Submit the project form by 11:30.** Description, technologies, team, video link, repository link; press submit. Owner: steward.

## How to pick up work

1. Choose an unchecked task in a workstream below. Say so in the team chat with the task identifier, so two people do not start the same one.
2. Read the task's brief in [implementation briefs](design/implementation-briefs.md) and the pages it names. The brief is the specification; this plan is only the order and status.
3. Branch `<initials>/<topic>`, keep to the brief's files and acceptance checks, run the tests the brief names, open a pull request against `main` that links the task identifier, and update the owning Wiki page plus [the log](log.md) in the same pull request.
4. For a coding agent: give it the brief's heading, the repository, and the instruction to stop at the brief's acceptance checks. Briefs marked agent-friendly need no camera and no laptop. Review the agent's pull request like any other.
5. The laptop is shared: follow [the team workflow](runbooks/team-workflow.md#sharing-the-one-snapdragon-laptop). Only Workstreams B, C2, G1, and G3 need it.

Workstream issues #19 to #26 were created on 2026-10-17 evening in the `SecondHands-AI/SecondHands` repository; the previous-idea issues #1 to #9 remain below. Next free identifiers: task SH-T-097, question SH-Q-020, source SH-S-044. Check again before using them.

## Dependencies and order

Open [the interactive HTML system map](design/demo-system-flow.html) for the runtime connections, build order, interfaces, and source-linked task details. Its badges describe remaining integration work as of 2026-10-18; this plan remains the live status owner.

```
A protocols (clinicians) ──────────────────────────┐
                                                   ▼
C1 perception ──► D1 analysis ──► E1 service ──► F1 Home + Clinic views ──► H demo
      │                ▲              ▲
      │                └── D2 protocol loader
      ├──► G1 recordings ──► G2 classifier ──► C2 NPU (with Qualcomm)
      └──► B6 laptop Tier 0 ──► B7 camera ──► G3 benchmarks ──► H demo
```

C1, D1, D2, and E1 can be built and tested on any computer with a fake backend and synthetic traces; they do not wait for the laptop or the clinicians. F1 can start against the prototype's message shapes today. A changes numbers, not structure, so it can land any time before the rehearsal.

[Workstream J](#workstream-j--positioning-analytics-and-decision-layer), added on 2026-10-17 evening, sits on top of C1, D1, and G1: the positioning feature set and filtering extend D1, the MediaPipe recorder extends G1, the decision layer consumes both, and its NPU task follows G2. [The positioning analytics page](design/positioning-analytics.md) owns the design and the per-task specifications.

## Timeline

| When | Must be true | Workstreams |
| --- | --- | --- |
| Tonight (17 Oct) | Protocol drafts started; C1 perception module and D1 analysis in review; Tier 0 environment building on the laptop; recordings scheduled | A, B6, C1, D1 |
| Sunday morning | Service streams the three messages against a fake backend; Home and Clinic views render them; camera chosen; first laptop fps numbers; handoff pack delivered to Qualcomm | B7, D2, E1, F1, C2 |
| Sunday midday | Live session on the laptop end to end; recordings taken; classifier trained or declared out; benchmarks table filled | G1, G2, G3 |
| Sunday afternoon | `main` frozen, rehearsal done, demo script final, evidence pages updated | H, I |
| After the event | Phone build, skin-screening path, sobriety protocol, validation studies | later items below |

## Workstream A · Clinical protocols

**Owner: the clinicians; Kate coordinates.** Brief [A](design/implementation-briefs.md#a--protocol-definitions-clinicians). GitHub: [issue #19](https://github.com/SecondHands-AI/SecondHands/issues/19).

- [ ] **SH-T-057 — Define CS-30 and SLS-01.** Fill the [protocol template](use-cases.md#protocol-template) for the 30-second chair stand and the single-leg stance, including adapted variants and the demo acceptance criteria. Record on the use-cases page, then as JSON under `src/secondhands/protocols/` once SH-T-061 exists.
- [ ] **SH-T-073 — Confirm the 5xSTS protocol and adaptations.** Resolve [SH-Q-015](design/5xsts-camera-assessment.md#sh-q-015--which-5xsts-protocol-and-adaptations-apply) for the remaining clinical sign-off and adaptations under the MotionVitals demonstration timing convention. Prepare the definition in parallel; finalize it after [SH-T-069](#workstream-i--documentation-and-pages) records the demonstration protocol outcome.
- [ ] **SH-T-046 — Define the clinical application.** Kate owns [issue #7](https://github.com/davidmoshal/SecondHands/issues/7); now scoped to the tracker's clinical family and the demo story.
- [ ] **SH-T-043 — Confirm the presentation lead.** Resolve [SH-Q-004](project.md#sh-q-004--presentation-lead); Kate remains proposed.

## Workstream B · Laptop and environments

**Owner: Vishwa (steward); camera tests with Cam and Jacqueline ([issue #2](https://github.com/davidmoshal/SecondHands/issues/2)).** Briefs [B6](design/implementation-briefs.md#b6--tier-0-environment-on-the-laptop) and [B7](design/implementation-briefs.md#b7--camera-selection). GitHub: [issue #20](https://github.com/SecondHands-AI/SecondHands/issues/20).

- [x] **SH-T-036 — Verify Mac-to-laptop access over Tailscale.** Done 2026-10-17: the steward's Mac connected with key-based SSH to the administrator account, forwarded 5173 and 8765 to the laptop's dashboard, and moved files with Taildrop; reconnection after a laptop restart is not yet observed. Procedure and findings in [the runbook](runbooks/mac-and-snapdragon-development.md#access-the-snapdragon-laptop-over-tailscale). [Issue #9](https://github.com/davidmoshal/SecondHands/issues/9).
- [ ] **SH-T-051 — Stand up Tier 0 on the laptop.** x64 Python 3.12 from the lockfiles, `just smoke-yolo-pose-executorch`, then a 60-second live run; record fps, latency, memory; commit `scripts/laptop-setup.ps1`. Status 2026-10-17 night: Tier 0 stands on the laptop at `C:\sh\SecondHands`; tests, both smoke checks, and the dashboard servers pass over Tailscale, with numbers and four quirks in [the Snapdragon observation](experiments-before-saturday.md#tier-0-on-the-snapdragon-laptop-observation). [`scripts/laptop-setup.ps1`](../scripts/laptop-setup.ps1) is committed and documented in [the runbook](runbooks/mac-and-snapdragon-development.md#set-up-tier-0-on-the-snapdragon-laptop); its full run on the laptop itself is still to do. Remaining: the 60-second live run with frames per second and memory, which waits for brief C1.
- [ ] **SH-T-049 — Select the demonstration camera.** One measured test per camera; resolve [SH-Q-006](design/tech-stack.md#sh-q-006--which-camera-serves-the-demonstration). Supersedes SH-T-041 for the tracker.
- [x] **SH-T-059 — Make the API port configurable.** Done on 2026-10-18 on branch `vp/service-views`: `SECONDHANDS_API_PORT` is read by `python -m secondhands.api` (default 8765, loopback only) and by `ui/vite.config.ts` for the `/api` proxy, so `SECONDHANDS_API_PORT=8800 just dev-api` and `SECONDHANDS_API_PORT=8800 just dev-ui` pair up; the port table in [the team workflow](runbooks/team-workflow.md#sharing-the-one-snapdragon-laptop) records it. Verified with a unit test and by running the service and the Vite proxy on port 8799 ([log entry](log.md#2026-10-18--tracker-session-in-the-service-sessions-api-sqlite-storage-home-and-clinic-views)).
- [ ] **SH-T-001 — Record the laptop configuration and event details.** RAM, Windows build, installed QAIRT and ExecuTorch versions, bundle location, remaining organizer questions on [the laptop page](hardware/snapdragon-x-elite.md).
- [ ] **SH-T-009 — Run the supplied DeepLabV3 bundle.** Keep the profiler evidence; it is the reference for the NPU runner in C2.

## Workstream C · Perception and the NPU

**Owner: Vishwa, with the Qualcomm engineer.** Briefs [C1](design/implementation-briefs.md#c1--perception-module-and-executorch-xnnpack-backend) (agent-friendly) and [C2](design/implementation-briefs.md#c2--qnn-backend-client-and-the-qualcomm-handoff). GitHub: [issue #21](https://github.com/SecondHands-AI/SecondHands/issues/21).

- [x] **SH-T-050 — Export a pose model to ExecuTorch and validate it.** `just smoke-yolo-pose-executorch`: 11.7 MB XNNPACK `.pte`, matches PyTorch within 3.3e-3 ([observation](experiments-before-saturday.md#yolo-pose-executorch-export-observation)).
- [ ] **SH-T-056 — Hand RTMPose and the classifier to the Qualcomm engineer.** Deliver the [handoff pack](references/models/pose-candidates.md#handoff-pack-for-the-qualcomm-engineer); record the returned `.pte`, runner build, delegation profile, CPU-fallback operators, and keypoint error; then `perception/executorch_qnn.py`. Status 2026-10-18: RTMPose-s (Apache-2.0, from the OpenMMLab ONNX, no mmpose) lowered to the NPU with zero CPU nodes and measured at 0.80 ms per inference on the laptop, keypoints within 1.2 px of PyTorch ([log](log.md#2026-10-18--rtmpose-s-runs-on-the-snapdragon-npu-through-executorch)); the Python backend driving the native runner (C2) is the remaining piece.
- [x] **SH-T-060 — Build the perception module.** Done on 2026-10-18 on branch `vp/perception-analysis`: `perception/base.py` interface and `Keypoints` type, the ExecuTorch XNNPACK backend with YOLO pose decoding (`perception/executorch_xnnpack.py`), the MediaPipe fallback stub, `perception/subject.py` (subject selection replaces the brief's highest-confidence rule: optional region of interest, box area weighted by proximity to the frame centre, and an IoU lock on the chosen person with re-acquisition after 10 missing frames; the chosen box, candidate count, and lock state are in every output line), `just recognize-pose`, `just download-pose-model`, and `tests/test_perception.py` against saved reference fixtures. Median forward time 56 to 57 ms per 640 px frame on the Mac CPU ([log entry](log.md#2026-10-18--perception-and-analysis-modules-with-a-replay-of-the-two-5xsts-recordings)).
- [ ] **SH-T-056 — Hand RTMPose and the classifier to the Qualcomm engineer.** Deliver the [handoff pack](references/models/pose-candidates.md#handoff-pack-for-the-qualcomm-engineer); record the returned `.pte`, runner build, delegation profile, CPU-fallback operators, and keypoint error; then `perception/executorch_qnn.py`. Status 2026-10-18: the RTMPose-s QNN `.pte` ran on the laptop NPU through `qnn_executor_runner.exe` at 0.80 ms per inference with keypoints within 1.2 px of PyTorch; the Python client exists on branch `vp/npu-backend` as `perception/executorch_qnn_rtmpose.py` (backend `executorch-qnn-rtmpose` over the native stream process, with crop tracking and SimCC decoding; tested on the Mac against a fake stream process, [log entry](log.md#2026-10-18--rtmpose-npu-backend-through-the-native-qnn-stream-process)). Open: run the backend on the laptop with the real process (`SECONDHANDS_QNN_SDK`, `SECONDHANDS_QNN_STREAM_EXE`, `SECONDHANDS_RTMPOSE_PTE`; [runbook](runbooks/mac-and-snapdragon-development.md#run-rtmpose-on-the-npu-in-the-tracker)), record the delegation profile and CPU-fallback operators, and the classifier handoff.
- [ ] **SH-T-035 — A useful component through ExecuTorch on the device.** Satisfied for the CPU once SH-T-051 runs the perception module live; the NPU half is SH-T-056.

## Workstream D · Analysis engine

**Owner: engineers; thresholds from Workstream A.** Briefs [D1](design/implementation-briefs.md#d1--analysis-angles-rep-counter-scorers) and [D2](design/implementation-briefs.md#d2--protocol-schema-and-loader), both agent-friendly. GitHub: [issue #22](https://github.com/SecondHands-AI/SecondHands/issues/22).

- [ ] **SH-T-093 — Four-metre gait speed and timed up and go on a calibrated course.** Implemented on 2026-10-18 on branch `vp/gait-and-tug` (not merged): `analysis/gait.py` (`Course`, `GaitSpeedTimer`: standing start, `walk_start` and `walk_end` at the first ankle crossing the start and finish lines, two trials, faster valid trial selected, 0.8 m/s flag), `analysis/tug.py` (`TugTimer` composing `SitToStandCounter`: cue to seat contact, phases seated, rising, walking out, turn, walking back, sitting; 12 s flag), protocols `gait-4m` and `tug` in `session.py`, `start {course}` / `set_thresholds {course}` / `cue` in `api/tracker.py`, Clinic-view results and course editor, Home-view instructions, `tests/test_gait_tug.py` and API tests ([log entry](log.md#2026-10-18--four-metre-gait-speed-and-timed-up-and-go-on-a-calibrated-course)). Calibration caveat: a single RGB camera gives no metres; the speed is only as good as the operator's placement of the two lines in the frame over the measured floor course, and the camera start event is the line crossing, not the foot lift. Validation route: a measured floor course with stopwatch timing beside the camera (SH-T-011) or a depth camera. Open: the dress run must choose the view (side: lines on `x`; frontal: lines on `y`) and set the lines; the frontal-view direction check and the turn detection have only been run on synthetic traces; the TUG cue is a button press, not the audio.
- [ ] **SH-T-092 — Two-minute step test and balance holds.** Mostly done on 2026-10-18 on branch `vp/step-and-balance`: `analysis/steps.py` (`StepTestCounter`: knee lift to the hip-to-knee midpoint, right-knee count, left tracked for alternation, 120 s clock with rests, `step` and `rep_event` events, cadence and status in the summary), `analysis/balance.py` (`BalanceHoldTimer` for side-by-side 10 s, forward knee lift and sideways leg lift 5 s per side; `hold_start`, `hold_end` with `held_ms` and reason, `foot_down`), protocols `step-2min`, `balance-sbs`, `balance-knee-lift`, `balance-side-leg` in `session.py`, the RehabMeasures step-test bands and the `reference_not_applicable` balance classification in `scorers.py`, tracker, storage, and UI wiring, `tests/test_steps_balance.py`, four tracker API tests ([log entry](log.md#2026-10-18--two-minute-step-test-and-balance-holds-in-the-analysis-engine)). Open: no recording or clinician count exists for any of the four protocols, so the lift, feet-together, and step tolerances are untested against people; support use and a request to stop stay manual; the two-minute window ran only shortened in tests; the start cue is the first lift unless the service calls `counter.start()`; no protocol JSON (SH-T-061).
- [ ] **SH-T-052 — Angles, rep counters, and scorers.** Mostly done on 2026-10-18 on branch `vp/perception-analysis`: `analysis/angles.py`, `reps.py` (sit-to-stand and squat hysteresis state machines emitting contract `rep_event`s plus `stand` and `shallow_attempt` events), `scorers.py` (CS-30, 5xSTS, SLS-01 placeholder), `session.py`; synthetic-trace tests in `tests/test_analysis.py`; `just replay-keypoints`. Both team recordings replay to five stands ([log entry](log.md#2026-10-18--perception-and-analysis-modules-with-a-replay-of-the-two-5xsts-recordings)). Frame-rate fix on 2026-10-18 on branch `vp/lowfps-counting`: the smoothing is time-based and switches the median off below about 20 frames per second, transitions fire on threshold crossings instead of a 100 ms dwell, the velocity gate spans 50 ms of real time, and the calibration takes the seated and standing levels from medians of confirmed sits and stands; both YOLO recordings now count the same stands at 60, 30, 20, 15, 12, and 10 frames per second with 5xSTS totals within 0.1 s of the 60 frames-per-second result, where before the first recording fell to 1 stand and the second to 3 at 15 frames per second and below ([log entry](log.md#2026-10-18--frame-rate-aware-stand-counting-at-10-to-30-frames-per-second)). Open: an RTMPose-s run of the second recording on the laptop NPU counts 5 of 6 stands at every rate, because its second stand rises only about 60 % as high as the first in that signal; the leg-drop range is learned per session from the running minimum and maximum, so a first partial rise would be counted until a full rise widens the range, unless references are set from a calibration step; the SLS-01 scorer has hold time and sway only, without arm-abduction or hop events; thresholds are code defaults until the D2 protocol loader exists.
- [ ] **SH-T-061 — Protocol schema, loader, and the two JSON files.** Validation with clear errors, overrides for Clinic-view threshold edits, `just validate-protocols`; files marked draft until Workstream A supplies values.

## Workstream E · Service and storage

**Owner: first of Vishwa or David to claim it.** Brief [E1](design/implementation-briefs.md#e1--tracker-session-in-the-service-sessions-api-storage), agent-friendly given C1 and D1. GitHub: [issue #23](https://github.com/SecondHands-AI/SecondHands/issues/23).

- [x] **SH-T-063 — Tracker session in the API.** Done on 2026-10-18 on branch `vp/service-views`: `api/tracker.py` with the WebSocket at `/api/tracker`, control messages `start`, `set_thresholds`, `stop`, `mark_baseline`, `note`, the streamed `pose` (about 15 Hz), `phase`, `stand`, `rep_event`, `session_summary`, and `resources`, one camera owner shared with the dashboard socket (409 on a second start), invalidation of the running attempt on a threshold change, and `tests/test_tracker_api.py` with a fake pose backend replaying a synthetic trace (five stands, then the summary). `SECONDHANDS_POSE_MODEL` names the `.pte`; `SECONDHANDS_VIDEO_SOURCE` replaces the camera with a recording. Verified end to end with the real ExecuTorch backend on a Mac against a committed recording; the live frame-rate finding is in the [log entry](log.md#2026-10-18--tracker-session-in-the-service-sessions-api-sqlite-storage-home-and-clinic-views).
- [x] **SH-T-062 — SQLite storage and sessions endpoints.** Done on 2026-10-18 on branch `vp/service-views`: `storage/db.py` (standard-library SQLite at `SECONDHANDS_DB_PATH` or `data/secondhands.sqlite`; participants by role label, sessions, rep events, baselines), `GET /api/sessions`, `GET /api/sessions/{id}`, `GET /api/sessions/{id}/export` (assessment record with participant label, protocol, total time, reps, per-rep transitions, quality, model, runtime, median inference time; no video), `POST /api/sessions/{id}/baseline`, `POST /api/sessions/{id}/note`; round-trip tests in `tests/test_tracker_api.py` ([log entry](log.md#2026-10-18--tracker-session-in-the-service-sessions-api-sqlite-storage-home-and-clinic-views)).
- [ ] **SH-T-075 — Define retention for 5xSTS recorded evidence.** Resolve [SH-Q-017](design/5xsts-camera-assessment.md#sh-q-017--how-long-is-recorded-evidence-kept).

## Workstream F · Frontend

**Owner: David.** Brief [F1](design/implementation-briefs.md#f1--home-and-clinic-views). GitHub: [issue #24](https://github.com/SecondHands-AI/SecondHands/issues/24).

- [ ] **SH-T-054 — Home and Clinic views.** Mostly done on 2026-10-18 on branch `vp/service-views` in `ui/src/tracker/` at `/tracker`: Home with one instruction from the mapping table in `messages.ts`, progress dots, and no numbers (tested); Clinic with the canvas overlay (skeleton, angles, box, hip trace; service preview or browser camera frame), measurements, phase, per-rep table, quality and flags, threshold editor (`set_thresholds`), runtime badge with median inference time and process CPU and memory, numeric baseline comparison, clinician note, stored sessions with export; mode switch; bigger-text, read-aloud, and contrast preferences per browser; reducer, mapping, rep-table, and Home-view tests; `bun run build` passes ([log entry](log.md#2026-10-18--tracker-session-in-the-service-sessions-api-sqlite-storage-home-and-clinic-views)). Open: the manual browser session at phone width and at 1280 px against the service has not been done; the baseline comparison is numbers, not brief F1's bar chart; the recognition dashboard remains at `/`.
- [x] **SH-T-076 — Generate 5xSTS patient/doctor concepts and build HTML prototypes.** Created the [GPT Image 2.5 concepts and interactive views](../docs/5xsts/index.html), consented local camera capture, synchronized sample review, and manual review/export. [Observed checks](../output/5xsts-review/verification.json) and [implementation limits](design/5xsts-camera-assessment.md#html-prototype-observation) distinguish fake-media browser verification from pending pose integration and clinical validation. This does not complete SH-T-054's tracker-service integration.
- [ ] **SH-T-013 — Demonstration interface polish.** Measured capture-to-display latency shown in the Clinic view; replaces the earlier assistive scope of this task.
- [x] **SH-T-071 — Generate three patient UI concepts with GPT Image 2.5.** Completed three [computer and phone concept boards](design/tech-stack.md#patient-ui-concepts) for older adults. [Verification](../output/images/patient-ui-2026-10-17/review.json): visually reviewed wording and controls, refined the third phone layout, checked PNG dimensions and receipt hashes, parsed JSON, checked changed local links, and scanned created text artifacts for credentials and personal paths. This task does not select a design or complete SH-T-054.

## Workstream G · Data, validation, and benchmarks

**Owner: engineers; two consenting team members for recordings.** Briefs [G1](design/implementation-briefs.md#g1--recording-and-labelling-tools), [G2](design/implementation-briefs.md#g2--window-classifier), [G3](design/implementation-briefs.md#g3--benchmarks-and-evidence). GitHub: [issue #25](https://github.com/SecondHands-AI/SecondHands/issues/25).

- [ ] **SH-T-064 — Recording and labelling tools, and the recordings.** `just record-keypoints`, `just label-reps`; chair stands and single-leg stance from two people; about 100 calibration frames; all under ignored `data/`.
- [ ] **SH-T-074 — Establish supported 5xSTS views and measurement tolerances.** Resolve [SH-Q-016](design/5xsts-camera-assessment.md#sh-q-016--which-camera-view-and-tolerances-are-supported) using the linked validation method.
- [x] **SH-T-077 — Collect varied seated-person test images.** Added 24 licensed internet photographs in [test images](test%20images/README.md), with a gallery, source credits, framing notes, and a verified file manifest. Coverage and measurement limits are recorded there; model evaluation remains separate.
- [x] **SH-T-070 — Compare the 22 remote catalog entries on ten seated images.** Completed [the catalog assessment, findings, and limitations](model-benchmark/README.md) and [offline HTML report](model-benchmark/index.html), retaining explicit unsupported and not-run reasons. [Verification](model-benchmark/results.json): all catalog/image dispositions present, input and source hashes checked, spatial overlays and semantic outputs kept distinct, desktop and phone layouts reviewed, CSV export checked, and public artifacts scanned for private data. This exploratory comparison does not establish ground-truth accuracy, clinical validity, or sustained runtime performance.
- [ ] **SH-T-053 — Train and export the window classifier.** Held-out accuracy and agreement with the rule counter; XNNPACK export; Qualcomm export attempt; adapter emitting `source: "classifier"`.
- [ ] **SH-T-065 — Benchmarks and evidence.** `experiments/benchmark_pose.py`; latency, fps, keypoint error, memory, sustained run per backend and tier; NPU evidence from C2; table on [the experiments page](experiments-before-saturday.md).
- [ ] **SH-T-011 — Validate against the reference instruments.** Stopwatch and clinician count agreement for one session per protocol, against the acceptance criteria from Workstream A. Replaces the earlier two-participant calibration scope.

## Workstream H · Demonstration and presentation

**Owner: Kate (proposed) with everyone's evidence.** GitHub: [issue #5](https://github.com/SecondHands-AI/SecondHands/issues/5). Brief [H](design/implementation-briefs.md#h--demonstration-script-and-presentation).

- [ ] **SH-T-002 — Agree the demonstration and acceptance criteria.** Participant, the two protocols, screens, success and failure behaviour, from Workstream A's criteria.
- [ ] **SH-T-015 — Demo script, presentation, and evidence.** `Wiki/hackathon/demo-script.md` against [the judging weights](hackathon/judging-criteria.md#scoring); only claims that have run. [Issue #5](https://github.com/davidmoshal/SecondHands/issues/5).
- [x] **SH-T-094 — Condense the seated-image benchmark into one pitch slide.** Created editable PowerPoint, offline HTML, and a PNG preview, with report links in the two slide formats. [Verification](model-benchmark/README.md#pitch-slide) records the source-count review, browser and contrast checks, and PowerPoint package inspection; desktop PowerPoint rendering remains untested.
- [x] **SH-T-096 — Add an all-model evidence ranking and non-run reasons slide.** Created the second slide in editable PowerPoint and offline HTML, a PNG preview, and a combined two-slide PowerPoint deck. [Verification](model-benchmark/README.md#model-ranking-slide) records all 22 entries, the selected joint-evidence ordering, six unsupported/not-run reasons, browser and contrast checks, and PowerPoint contents and links; desktop PowerPoint rendering remains untested.
- [ ] **SH-T-014 — Rehearse on the frozen `main`.** On the laptop, over the chosen camera, both views; record what went wrong.

## Workstream I · Documentation and Pages

**Owner: Vishwa; anyone may contribute.** Brief [I](design/implementation-briefs.md#i--documentation-sync). GitHub: [issue #26](https://github.com/SecondHands-AI/SecondHands/issues/26).

- [ ] **SH-T-095 — Camera mode on the Pages app for parallel data collection.** Built on 2026-10-18 on branch `vp/browser-camera`: the static app (`docs/app/`) gains "Use my camera (beta)" beside the replay; MediaPipe Pose Landmarker lite runs in the browser, its 33 landmarks map to COCO-17, a TypeScript sit-to-stand counter (5xSTS thresholds) drives the unchanged Home and Clinic views, and the keypoint trace (service JSONL schema, `source: browser/mediapipe`) and a summary download at the end; nothing is uploaded. Open: a real sit-to-stand run on a phone and a laptop browser, and a check that `make_dataset --traces` accepts the downloaded traces ([log entry](log.md#2026-10-18--camera-mode-on-the-pages-app)).
- [x] **SH-T-087 — Recover the protocol and presentation source files.** Restored the 14 missing documents and six additional pitch deliverables from the supplied folder; [source SH-S-040](index.md#source-records) records scope and limits. Verified source-copy SHA-256 hashes, preservation of existing package files, local links and heading targets, Markdown whitespace, and publication-sensitive content; restored index, log, and presentation-checklist links. Clinical endpoint reconciliation remains open.
- [ ] **SH-T-048 — Update the Wiki, README, proposal, and issues to the tracker direction.** Keep the assistive story as an extension; update [issues #1 to #7](https://github.com/davidmoshal/SecondHands/issues) descriptions.
- [ ] **SH-T-069 — Close the MotionVitals decisions.** Collect the votes from [issue #33](https://github.com/SecondHands-AI/SecondHands/issues/33), record each answer under [SH-Q-007 to SH-Q-013](motionvitals-decision.md#questions), then update the plan, briefs D1, D2, E1, Workstream G acceptance, and Workstream H with the adopted items and the outcomes.
- [ ] **SH-T-055 — Link the teammates' documents.** PRD, TDD, frontend document, from [the document map](design/tech-stack.md#document-map-for-the-team) and the index.
- [x] **SH-T-072 — Document 5xSTS camera capture and clinician review.** Added the [design owner](design/5xsts-camera-assessment.md), reference capture and video alignment, phase-specific differences, synchronized review panels, and links to existing specifications. Verified changed local links, heading targets, and Markdown whitespace; implementation and clinical validation remain open.
- [ ] **SH-T-042 — Confirm GitHub owner accounts.** Resolve [SH-Q-003](project.md#sh-q-003--github-accounts-for-the-named-owners) so the remaining owners can be assigned.
- [ ] **SH-T-034 — Expand the design documentation.** Now covered by the tech stack, briefs, and team workflow pages; close by linking them from [the design index](design/index.md) and removing the stale proposal list.
- [x] **SH-T-086 — Map the systems for a full-stack working demo in HTML.** Created [the interactive flowchart](design/demo-system-flow.html), with system flow, build dependencies, contracts, existing-component limits, and model/runtime extensions. Verified all detail panels, keyboard tabs, zoom, offline desktop/mobile rendering, print output, local links, and sensitive-content patterns. This completes the planning artifact; the linked engineering tasks remain open.

## Workstream J · Positioning analytics and decision layer

**Owner: to be claimed; Jacqueline requested the plan, the clinicians answer SH-T-082.** Design and task specifications: [positioning analytics stack](design/positioning-analytics.md). The first three tasks need no camera and no laptop.

- [ ] **SH-T-078 — Feature set and causal filtering.** `analysis/features.py`, `analysis/filters.py`, per-repetition metrics, synthetic-trace tests, `just replay-keypoints --protocol 5xsts`. Spec: [SH-T-078](design/positioning-analytics.md#sh-t-078--feature-set-and-causal-filtering). Extends D1.
- [ ] **SH-T-079 — MediaPipe Pose recorder and replay files.** Real `perception/mediapipe_pose.py`, `just record-keypoints` from a webcam or a video file, Pose Landmarker bundle download, replay through SH-T-078. Spec: [SH-T-079](design/positioning-analytics.md#sh-t-079--mediapipe-pose-recorder-and-replay-files). Extends C1 and G1.
- [ ] **SH-T-080 — Decision layer with weighted evidence.** `decisions/evidence.py` and `decisions/attempt.py`; weights from the protocol JSON; rules reproduce D1 exactly; zero-weight sources never change a decision. Spec: [SH-T-080](design/positioning-analytics.md#sh-t-080--decision-layer-with-weighted-evidence).
- [ ] **SH-T-081 — Vision-Jev adapter on selected frames.** `decisions/jev.py` from the benchmark adapter; four 5xSTS questions on the reference snapshots and up to five endpoint frames, after the attempt, default weight zero, derived revision. Spec: [SH-T-081](design/positioning-analytics.md#sh-t-081--vision-jev-adapter-on-selected-frames).
- [ ] **SH-T-082 — Confirm the 5xSTS clinical data set with the clinicians.** Resolve [SH-Q-019](design/positioning-analytics.md#sh-q-019--which-5xsts-measurements-go-into-the-record-and-the-review-view); transcribe the required rows into the protocol JSON. Depends on SH-T-073.
- [ ] **SH-T-083 — NPU delegation evidence for the window classifier.** Qualcomm-backend export of the SH-T-053 classifier, native runner on the laptop, profiler or ETDump trace, CPU-fallback operators, warmed latency. Spec: [SH-T-083](design/positioning-analytics.md#sh-t-083--npu-delegation-evidence-for-the-window-classifier). Needs the laptop.
- [ ] **SH-T-084 — Assessment record, export, and Clinic panels for the positioning data.** Storage and export rows, evidence lists, derived revisions, repetition table, quality lane, evidence popover; feed the clinician prototype or its React successor from a replayed recording. Spec: [SH-T-084](design/positioning-analytics.md#sh-t-084--assessment-record-export-and-clinic-panels-for-the-positioning-data). Extends E1 and F1.
- [ ] **SH-T-085 — Validate the decision layer on held-out clips.** Ten held-out clips, independent annotation, agreement per source, false and missed flags, abstention share; precondition for any non-zero weight under [SH-Q-018](design/positioning-analytics.md#sh-q-018--which-evidence-sources-may-influence-a-displayed-result). Spec: [SH-T-085](design/positioning-analytics.md#sh-t-085--validate-the-decision-layer-on-held-out-clips).
- [ ] **Resolve SH-Q-018 — Which evidence sources may influence a displayed result?** Team decision recorded on [the positioning analytics page](design/positioning-analytics.md#sh-q-018--which-evidence-sources-may-influence-a-displayed-result); the recommended demonstration default is rules only with the other sources shown at weight zero.

## Later

- [ ] **SH-T-058 — Assess the skin-screening model path.** After the movement demonstration is stable; privacy design first.
- [ ] **SH-T-066 — Phone build feasibility.** Re-export the pose model for a Snapdragon phone chipset with the Qualcomm backend, an Android shell around the ExecuTorch runtime, the same protocol files; record what changes.
- [ ] **SH-T-067 — Field sobriety protocol draft.** Walk-and-turn and one-leg-stand clues from [the requirement page](requirements/field-sobriety.md), with the legal and validation conditions stated before any implementation.
- [ ] **SH-T-038 — Phone camera over Wi-Fi.** Input compatibility, latency, disconnects.

## Previous idea: assistive control

The tasks below belong to the gesture-control proposal that preceded the tracker. Their code and evidence are reused (capture, trigger engine, dashboard, model experiments). Unchecked items are retained for the extension; none is required for the hackathon demonstration unless listed in a workstream above.

### Team coordination

The GitHub issues below were created for the previous idea on 2026-10-17 and remain the team's named coordination points until SH-T-048 updates them. The workstreams above are the current checklist. Issue descriptions contain the requested owners; only confirmed GitHub accounts receive formal assignments.

| Workstream | GitHub issue |
| --- | --- |
| Hackathon stack review | [Review the stack and Snapdragon deployment path](https://github.com/davidmoshal/SecondHands/issues/1) |
| Femto Bolt hardware | [Windows laptop first, then Dell Snapdragon](https://github.com/davidmoshal/SecondHands/issues/2) |
| Model evaluation | [Evaluate five local candidates](https://github.com/davidmoshal/SecondHands/issues/3) |
| UI | [Review and extend the dashboard](https://github.com/davidmoshal/SecondHands/issues/4) |
| Presentation | [Confirm the lead and prepare the presentation](https://github.com/davidmoshal/SecondHands/issues/5) |
| 3D room simulation | [Build the browser room with optional Quest 2 WebXR viewing](https://github.com/davidmoshal/SecondHands/issues/6) |
| Clinical application | [Define the clinical application — Kate](https://github.com/davidmoshal/SecondHands/issues/7) |
| Laptop remote access | [Set up Tailscale — Vishwa](https://github.com/davidmoshal/SecondHands/issues/9) |

- [ ] **SH-T-041 — Resolve the Dell camera path.** [SH-Q-002](hardware/femto-bolt.md#sh-q-002--which-capture-path-works-on-the-dell) is partially resolved by the local bridge. Record sustained capture, timeout diagnosis, reconnect/reboot recovery, measured distance accuracy, and application integration evidence before closing the remaining scope.

### Project setup

**Phase 1: Mac foundation.**

- [x] **SH-T-018 — Configure Python and Vue packages.** Python 3.12, uv locking, optional PyTorch dependencies, and the original Vue 3/TypeScript/Vite scaffold were configured. SH-T-047 supersedes the frontend selection. [Setup checks](project.md#setup-verification) passed on the Mac.
- [x] **SH-T-021 — Add just commands.** Setup, model download, image/camera inference, dashboard services, tests, and the ExecuTorch smoke check are exposed through the [justfile](../justfile).
- [x] **SH-T-020 — Document shared Mac/PC development.** [The runbook](runbooks/mac-and-snapdragon-development.md) covers separate environments, Git synchronization, T3 execution context, and known Windows dependency limits. Remote connection and PC execution remain untested.

### Models

**Phase 2: establish about five runnable candidates on the Mac before porting.** The first completed baseline below contains two recognition bundles; the other three are separate integrations. A compatibility blocker must be recorded and does not count as a working model.

#### Reference review

- [x] **SH-T-019 — Record model references.** [The model index](references/models/index.md) contains the top five, individual detail pages, and other retained candidates from the captured chats.

#### Mac integrations

- [x] **SH-T-023 — Integrate MediaPipe Face Landmarker and Gesture Recognizer.** Both run on public sample images, with checked downloads, structured results, image/camera CLIs, and dashboard integration. [Observed results](experiments-before-saturday.md#mediapipe-baseline-observations); physical-camera use and participant accuracy remain untested.
- [x] **SH-T-026 — Integrate Laya Vision 201M.** The isolated CLI loads pinned weights, answers configurable image questions on Mac MPS and CPU, and records runtime, latency, memory, and failures. [Observed results](experiments-before-saturday.md#decision-model-image-observations) include an incorrect face classification. Dashboard integration and participant accuracy remain open.
- [x] **SH-T-027 — Integrate Mapika Decider 2B Vision.** The isolated CLI runs pinned weights on Mac MPS, with its MPS patch active. [The same image questions](experiments-before-saturday.md#decision-model-image-observations) establish output and cost differences from Laya; the participant benchmark, dashboard integration, and Windows path remain unverified.
- [x] **SH-T-028 — Integrate SmolVLM-500M-Instruct locally.** The isolated CLI executes pinned weights on Mac MPS and records image-conditioned text, runtime, latency, and memory. [Observed results](experiments-before-saturday.md#decision-model-image-observations) include an incorrect face classification. Generated text is not a typed decision score; dashboard integration and an ExecuTorch port remain separate work.

### Recognition features

**Phase 3: turn observations into configurable command experiments.** Implemented features below are deterministic logic over MediaPipe measurements, not validated intention recognition.

- [x] **SH-T-029 — Implement configurable trigger rules.** Face, hand, either, combined, and hand-then-face sequence modes include hold, hysteresis, confirmation timeout, cancellation, release, and cooldown. [Trigger behavior and limits](design/recognition-and-triggers.md#trigger-policy).
- [x] **SH-T-030 — Implement session calibration.** Collect neutral/deliberate measurements, show signal separation, and suggest an experimental threshold pair. Collection disables simulation; data stays in memory.
- [x] **SH-T-031 — Bound work and reject old results.** One camera owner, one frame job, session/frame/mapping identity, invalidation after control changes, and cleanup on Stop/disconnect are implemented and [tested](experiments-before-saturday.md#dashboard-implementation-observations).
- [ ] **SH-T-040 — Connect a decision model to candidate events.** Supply selected images, context, and configurable choices after a possible command is detected. Bound outstanding requests and reject expired decisions; do not require a large model on every frame.
- [ ] **SH-T-032 — Investigate independent face/hand thresholds.** Proposed improvement: current mappings share one activation/release pair, so applying one modality's calibration replaces that pair for both cues.
- [ ] **SH-T-033 — Add temporal movement experiments.** After selecting a movement such as nodding, test observations over time. MediaPipe video tracking alone does not implement movement-sequence recognition.

### UI

**Phase 4: let the team inspect capabilities and try command mappings.**

- [x] **SH-T-047 — Migrate the dashboard to React and Bun.** Completed the user-requested [issue #11](https://github.com/davidmoshal/SecondHands/issues/11) implementation with the same Python API, controls, and layout. Bun replaces pnpm; [verification](experiments-before-saturday.md#react-and-bun-migration-observations) covers locked installation, interaction tests, types, build, and stopped browser checks. Windows execution remains part of SH-T-010.
- [x] **SH-T-025 — Implement the live exploration dashboard.** The dashboard connects to the Python service and displays matched preview/landmarks, facial blendshapes, hand categories, timings, mapping controls, calibration, bounded history, and a simulated lamp. Comparison freezes existing MediaPipe results; three unintegrated candidates are labeled honestly. [Verification](experiments-before-saturday.md#dashboard-implementation-observations).
- [ ] **SH-T-003 — Verify the physical Mac camera and live dashboard.** Start capture, inspect real face/hand output, exercise mappings, and check Stop/restart. Public-image and mocked-camera checks do not complete this task.
- [ ] **SH-T-044 — Build and connect the 3D room simulation.** Under [issue #6](https://github.com/davidmoshal/SecondHands/issues/6), David and Vishwa will make an accepted gesture or facial command change a light in a browser-based room. Follow [the approved direction](project.md#established-user-direction); confirm the command/state connection and demonstrate the response. No implementation is complete yet.
- [ ] **SH-T-045 — Try optional Quest 2 viewing through WebXR.** Use the same room as a web experience, without an Android SDK. Record headset/browser compatibility, connection setup, and whether the selected movement remains observable when the participant wears the headset. Keep ordinary browser viewing available. Coordinate through [issue #6](https://github.com/davidmoshal/SecondHands/issues/6).

### Design and ExecuTorch

**Phase 5: document boundaries and establish useful framework execution.**

- [x] **SH-T-024 — Document the initial design and run ExecuTorch on the Mac.** [Design docs](design/index.md) exist. ExecuTorch 1.5.1 exported and executed an untrained XNNPACK CPU network with outputs matching PyTorch on 12 synthetic inputs. [Smoke result](experiments-before-saturday.md#executorch-cpu-smoke-observation); this is not a recognition model.

### Comparison and selection

**Phase 6: measure the candidates on relevant observations.** [The experiment topic](experiments-before-saturday.md) owns methods and results. Its older Laya/Mapika/MobileCLIP2 benchmark remains a proposal; the five-candidate integration goal above is the newer direction.

- [ ] **SH-T-004 — Collect and label comparison observations.** Include deliberate, neutral, and ambiguous movements from two volunteers; retain personal recordings outside Git.
- [ ] **SH-T-005 — Build a repeatable comparison runner.** The shared image CLI now preserves distinct output types, versions, and timings for three candidates on the same inputs. Dataset-level aggregation and the labeled participant comparison remain to be implemented.
- [ ] **SH-T-006 — Run the Mac comparison.** Record accuracy, false activations, abstention, median/p95 latency, memory, calibration effort, and configurability. Smoke tests are not these measurements.
- [ ] **SH-T-007 — Select the initial integration candidate.** Record the choice and evidence under [SH-Q-001](project.md#sh-q-001--model-and-runtime-selection), including licensing and remaining PC checks.

### Snapdragon deployment

**Phase 7: verify the actual hackathon PC.** [The Compute summary](hackathon-compute.md) owns the supplied stack and unresolved event details. Mac success does not establish Windows ARM64 or NPU compatibility.

- [ ] **SH-T-010 — Run SecondHands on the PC.** Verify dependencies, camera, selected models, dashboard, output quality, latency, and memory. Record blockers and revise the provisional model choice if necessary.

### Physical demonstration

**Phase 8: connect the validated interaction to an actual object.** This remains separate from the implemented virtual lamp.

- [ ] **SH-T-008 — Test physical control manually.** Verify the selected microcontroller/actuator independently of recognition.
- [ ] **SH-T-012 — Connect recognition to the physical action.** Exercise deliberate, neutral, ambiguous, and failed-input cases against the agreed behavior.

### Optional experiments

These remain outside the initial completion requirement; record results in [experiments](experiments-before-saturday.md).

- [ ] **SH-T-017 — Investigate SmolVLM's Qualcomm ExecuTorch path.** Verify the recipe/version/Windows route before porting. The cited Android recipe is not a ready-made Compute PC package.
- [ ] **SH-T-016 — Evaluate Clef-Flash as a higher-level decision layer.** Subject to memory and runtime feasibility; it remains deferred, not excluded.
- [x] **SH-T-068 — Record the local Snapdragon depth bridge setup.** (Renumbered from a second SH-T-047 on 2026-10-17.) The [setup summary](setup/ms-09-femto-bolt-bridge.md) records the failed SDK route, successful depth/person verification, launch instructions, and later timeout from saved evidence. Applications and private captures remain outside this repository; no fresh camera test or SecondHands integration is claimed.
- [ ] **SH-T-037 — Connect Orbbec Femto Bolt.** The [hardware procedure](hardware/femto-bolt.md) now links successful standalone Snapdragon bridge tests. The originally requested x86 reference test, sustained reliability, measured accuracy, and SecondHands integration remain open. Record driver, Viewer, Python, and application results separately. This replaces the Astra 2 hardware task.
- [ ] **SH-T-039 — Explore audio recognition.** Select a useful audio interaction and candidate model if time permits; none is implemented yet.
