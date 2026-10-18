# Wiki change log

## 2026-10-18 — Missing MotionVitals source files restored

Added all 20 missing project documents from the user-supplied MotionVitals AI folder: 13 protocols and output/benchmark documents, the [presentation-readiness brief](MotionVitals%20AI/PRESENTATION_AND_1PM_READINESS.md), and six [pitch deliverables](MotionVitals%20AI/pitch-deliverables/PITCH_STRATEGY.md). Preserved all 17 existing package files and excluded `.DS_Store` operating-system metadata. Restored pending links in the [index](index.md), this log, and the [plan](plan.md); source SH-S-040 records provenance and import limits. Verified source-copy SHA-256 hashes, existing-file preservation, local links and heading targets, Markdown whitespace, and publication-sensitive content, with independent read-only Claude review. The imported sources remain drafts: their conflicting 5xSTS endpoints and unconfirmed organizer requirements are not resolved by copying them, and their technical, clinical, and commercial claims were not independently reverified.

## 2026-10-18 — Protocol branch merged with current main

Preserved both branches' Wiki navigation, change records, and tasks, including main's handoff, positioning analytics, and interactive system map. Removed committed conflict markers from the incoming log. The [source record SH-S-039](index.md#source-records) identifies 14 referenced documents absent from the checkout and fetched Git history; retained their filenames as pending references and added [SH-T-087](plan.md#workstream-i--documentation-and-pages) for recovery. The presentation checklist now waits for endpoint reconciliation without selecting a clinical protocol. Reviewed with Claude; checked the merged diff, retained content, local links and heading targets, Markdown whitespace, and new publication-sensitive content. This documentation-only merge does not establish clinical validation or application behavior.

## 2026-10-18 — Phase classifier runs on the Snapdragon NPU

Lowered the committed `models/phase_mlp/phase_mlp.pt` to the Hexagon NPU on the laptop with [`experiments/phase_classifier/export_phase_qnn.py`](../experiments/phase_classifier/export_phase_qnn.py) (SC8380XP, FP16): one QNN delegate call, 58,880-byte `.pte`. The native runner, 10 warm-up and 200 timed inferences: **0.035 ms per window**. Logits on the reference window differ from PyTorch by at most 0.003 and give the same class. Together with [RTMPose-s on the NPU](#2026-10-18--rtmpose-s-runs-on-the-snapdragon-npu-through-executorch) this is the second SecondHands model verified on the Hexagon; the classifier's held-out accuracy (0.60 to 0.66 per frame, 0.70 to 0.82 within 100 ms of a phase boundary, two training recordings) means it is shown beside the rules as evidence, never as the count. Updated SH-T-088 in [the plan](plan.md).

## 2026-10-18 — System 1 phase classifier: rule-labelled MLP, XNNPACK export, QNN export script

Built the System 1 phase classifier for [SH-T-088](plan.md#workstream-g--data-validation-and-benchmarks) on branch `vp/phase-classifier` (on top of `vp/perception-analysis`, not merged). `src/secondhands/analysis/phase_features.py` turns a stream of `Keypoints` into a fixed 180-float window: per frame the hip, knee, ankle, and shoulder midpoint heights, the leg drop, and the torso length, smoothed as `session.py` smooths the leg drop, the leg drop normalised to the running seated-to-standing range exactly as the counter sees it, the torso relative to its seated value, and the four heights as body-relative lengths in seated-torso units (hip above ankle, knee below hip, ankle below knee, shoulder above hip); 30 samples at stride 2 cover about one second of a 60 fps recording, the first frame is repeated when fewer exist, and frames without confident hips and knees are an all-minus-one sentinel. `experiments/phase_classifier/` holds `make_dataset.py` (perception on the two team recordings into ignored `artifacts/keypoints/`, rule labels per frame, augmentation by time scale 0.8 to 1.2, framing zoom and shift, coordinate jitter, and short gaps, plus 40 synthetic sit-to-stand sessions built like the analysis tests with eased ramps, overshoot, partial sits, and gaps), `train.py` (`PhaseMLP` 180-64-32-5, ReLU, class-weighted cross-entropy, Adam, 60 epochs, about 30 seconds on the Mac CPU for three models), `phase_model.py` (the module alone, Linear and ReLU only, one `(1, 180)` float input, logits out), `export_xnnpack.py`, and `export_phase_qnn.py`, a copy of [the laptop recipe's export script](../experiments/qnn/README.md) with only the model, weights, and inputs changed; it compiles but has not run, since the QNN toolchain exists only on the laptop. `src/secondhands/analysis/phase_classifier.py` is the runtime adapter (`PhaseClassifier(pte)` with `predict(window)` through the ExecuTorch runtime, skipping cleanly without a file or runtime) and the agreement helper; `just replay-keypoints <jsonl> --protocol 5xsts --classifier <pte>` adds `classifier_agreement` and `classifier_median_ms` to the session summary. The rules stay authoritative and the classifier changes no count. Recipes `just phase-dataset`, `just phase-train`, `just phase-export-xnnpack`; tests in `tests/test_phase_classifier.py`; the 58 KB state dict and its metadata are committed under `models/phase_mlp/`.

Labels are the rules' phases read from their events rather than the counter's live state: the state lags each movement by the debounce and by the time the smoothed velocity needs to settle (300 to 400 ms on these fast transitions), so a frame's label is taken from the `stand` and `rep_event` boundaries (`rise_start_ms`, `stand_ms`, `sit_start_ms`, `seated_ms`), with each recording labelled on a second pass after the leg-drop range was learned on a first pass so the first rise is labelled like the others. Held out by recording (train on one recording with its augmentations plus synthetic traces, test on the other, un-augmented): first recording 0.664 frame accuracy (per class seated 0.62, rising 0.33, standing 0.90, sitting 0.61) and 0.819 when a prediction may match the rule phase within 100 ms of a boundary; second recording 0.602 (seated 1.00, rising 0.35, standing 0.67, sitting 0.42, invalid 1.00) and 0.705 within 100 ms. The confusions are rising against sitting and seated against sitting near boundaries; the second recording's rules label a partial sit followed by a second rise as `sitting` until the stand is confirmed, and the first recording's participant pauses only 170 to 230 ms between sits and rises, so these are boundary cases that one second of context does not settle. Longer training, more real-data weight, or fewer synthetic windows all did worse in a five-configuration sweep. The committed model is trained on both recordings plus synthetic traces, so its agreement on the recordings is in-sample, not held-out: replayed live with the running calibration, 0.909 on the first recording (per rep 0.93, 0.93, 0.95, 0.86) and 0.639 on the second (per rep 0.60, 0.61, 0.73, 0.50, 0.63). The second number is lower partly because the live rules themselves label the second recording differently from the two-pass labels the model learned (the two rule replays agree on 98.7 percent of frames for the first recording and 60.5 percent for the second, where the range is not calibrated until the first rise ends and the walk-in precedes the seat). XNNPACK export on the Mac (Apple silicon, ExecuTorch 1.5.1, torch 2.14.1): 58,772-byte `.pte`, one XNNPACK delegate, maximum absolute difference from PyTorch 6.7e-6 over 20 dataset windows, median forward time 0.011 ms. Tests: `just test-vision` 70 passed and 1 skipped; `ruff check` and `ruff format --check` clean on the new files. The NPU run on the laptop (export through `export_phase_qnn.py`, native runner, latency and agreement) is the remaining step of SH-T-088.

## 2026-10-18 — Tracker session in the service, sessions API, SQLite storage, Home and Clinic views

Implemented briefs [E1](design/implementation-briefs.md#e1--tracker-session-in-the-service-sessions-api-storage) and [F1](design/implementation-briefs.md#f1--home-and-clinic-views) on branch `vp/service-views` (built on `vp/perception-analysis`), not yet merged. `src/secondhands/api/tracker.py` adds a second WebSocket at `/api/tracker` that runs camera frames through the perception backend on one worker thread and through `SessionAnalyzer` on the event loop, streaming `pose` (keypoints, angles, phase; throttled to about 15 Hz, with an optional JPEG preview at about 5 Hz), `phase`, `stand`, `rep_event`, `shallow_attempt`, `session_summary`, and, when `psutil` is importable, a `resources` message every second. The dashboard and tracker sockets share one camera owner; a second `start` is answered with `{"type": "error", "status": 409}`. `src/secondhands/storage/db.py` is a standard-library SQLite store (participants by role label, sessions, rep events, baselines) at `SECONDHANDS_DB_PATH` or `data/secondhands.sqlite`, served by `GET /api/sessions`, `GET /api/sessions/{id}`, `GET /api/sessions/{id}/export` (an assessment record with participant label, protocol, total time, reps, per-rep sit-to-stand and stand-to-sit times, quality, flags, thresholds, model, runtime, median inference time, note; no video), `POST /api/sessions/{id}/baseline`, `POST /api/sessions/{id}/note`, and `GET /api/protocols`. `SECONDHANDS_API_PORT` is honoured by `python -m secondhands.api` and by the Vite proxy; `SECONDHANDS_POSE_BACKEND`, `SECONDHANDS_POSE_MODEL`, and `SECONDHANDS_VIDEO_SOURCE` (a recording in place of the camera, on the file's own clock) select the backend, the model file, and the frame source. `ui/src/tracker/` adds the Home view (one instruction from a mapping table in `messages.ts`, progress dots, no numbers, bigger text, read-aloud, contrast preferences) and the Clinic view (canvas overlay over the service preview or the browser camera, measurements, phase, per-rep table, quality and flags, threshold editor sending `set_thresholds`, runtime badge with the median inference time and process CPU and memory, baseline comparison, clinician note, stored sessions with export), reachable at `/tracker` from `just dev-ui` with a mode switch; the recognition dashboard stays at `/`.

Deviations from the briefs. The control messages follow the task as assigned rather than brief E1's names: `start {protocol, participant_label, camera_index, thresholds, preview}`, `set_thresholds` (which invalidates the running attempt and restarts the count), `stop`, `mark_baseline`, `note`; there is no `pause` or `select_protocol`, because the protocol is chosen at `start` and thresholds are the only live edit. Baseline comparison is a numeric before-and-after, not the bar chart of brief F1's `Progress.tsx`. The `resources` message uses `psutil`, which is present only through the `pose` extra's `ultralytics` dependency, so the service skips it when the import fails.

Checks. `tests/test_tracker_api.py` drives the socket with a fake pose backend replaying a synthetic 5xSTS trace: five `stand` events and a stored summary with five reps, throttling, threshold invalidation, the 409 refusal, cleanup on disconnect, storage round trips, export fields, the port variable. `uv run pytest`: 72 passed, 4 skipped (perception integration tests skip without `artifacts/`); `bun run --cwd ui test`: 16 passed (message reducer, instruction mapping, rep table, Home view shows no digits, preferences); `bun run --cwd ui build` passes; `ruff check` and `ruff format --check` clean. End to end with the real backend on the Mac: `SECONDHANDS_API_PORT=8799 SECONDHANDS_VIDEO_SOURCE=<first committed 5xSTS recording> just dev-api` streamed YOLO11n-pose through ExecuTorch XNNPACK at about 18 frames per second (140 frames in 7.8 s, median inference 49.8 ms, model load 2.9 s, process memory about 450 MB) and stored and exported the session. Finding: that live run counted 3 of the clip's 5 stands, and an offline replay using every third frame (about 20 frames per second) counts 4, while the 60 frames-per-second replay counts 5; on this very fast performer (rises of 230 to 450 ms) the median-of-three and 120 ms smoothing lose stands at low frame rates, so the live frame rate on the laptop and the smoothing settings need checking before the count is trusted. Not verified: a live camera (this agent's terminal has no camera authorization on macOS) and a manual browser session at phone width and 1280 px. Plan: SH-T-063, SH-T-062, and SH-T-059 checked; SH-T-054 status recorded with the open items.

## 2026-10-18 — RTMPose-s runs on the Snapdragon NPU through ExecuTorch

Lowered the RTMPose-s export from [the ONNX-to-PyTorch route](../experiments/rtmpose/README.md) to the Hexagon NPU on the laptop with [`experiments/qnn/export_rtmpose_qnn.py`](../experiments/qnn/export_rtmpose_qnn.py) (SC8380XP, FP16): one QNN delegate call, zero CPU nodes, 12,158,720-byte `.pte`. The native runner executed it with 5 warm-up and 50 timed inferences: **0.80 ms per inference** (40.2 ms for 50). On the real sample crop the NPU's decoded keypoints sit within 1.21 px of PyTorch on average, 4.55 px at most, 15 of 17 joints within 2 px, nose at the same pixel; SimCC bins differ by up to 0.46 in FP16. Compared with the YOLO11n-pose CPU path on the same laptop (84 to 88 ms per frame) this is roughly a hundredfold. The runner must be started from the model's folder because the input list is read relative to the working directory. Not yet done: the perception backend that drives this runner from Python (brief C2), live camera frames, and a delegation trace beyond the runner's own log (`etdump.etdp` was written). Updated [the plan](plan.md#workstream-c--perception-and-the-npu) under SH-T-056.

## 2026-10-18 — RTMPose as pure PyTorch, with a .pt2 for the NPU and an XNNPACK check

Added [`experiments/rtmpose_onnx_executorch.py`](../experiments/rtmpose_onnx_executorch.py), the `smoke-rtmpose-onnx-executorch` recipe, [`experiments/rtmpose/README.md`](../experiments/rtmpose/README.md), and the laptop script [`experiments/qnn/export_rtmpose_qnn.py`](../experiments/qnn/export_rtmpose_qnn.py) at the user's request, after the `qai_hub_models` RTMPose wrapper failed because it imports mmpose. The route starts from the official OpenMMLab mmdeploy ONNX of `rtmpose-s_simcc-body7_pt-body7_420e-256x192` (Apache-2.0, the file `rtmlib` downloads; zip SHA-256 `7673922e…d802`), fixes the batch with `onnxslim`, converts with `onnx2torch` (two `Clip` nodes needed their empty optional `max` input removed, one `Reshape` needed a static shape), and exports with `torch.export` to `artifacts/rtmpose/rtmpose_body2d.pt2`, a graph of only aten ops. Measured on the Mac CPU: PyTorch versus onnxruntime max abs diff 1.35e-05 on the SimCC outputs; `.pt2` reload diff 0.0; ExecuTorch 1.5.1 XNNPACK `.pte` diff 1.42e-05 with identical decoded keypoints, median forward 6.7 ms over 10 runs, 202 nodes delegated and 26 on the portable CPU operators. On the public `bus.jpg` crop all 17 keypoints land on the selected person, the nose on his face. No NPU result exists yet; the `.pt2` still has to be lowered on the laptop with the new QNN script. Weights, ONNX, `.pt2`, and `.pte` files stay in the ignored `artifacts/rtmpose/`. No plan or identifier changes.

## 2026-10-18 — Perception and analysis modules, with a replay of the two 5xSTS recordings

Implemented briefs [C1](design/implementation-briefs.md#c1--perception-module-and-executorch-xnnpack-backend) and [D1](design/implementation-briefs.md#d1--analysis-angles-rep-counter-scorers) on branch `vp/perception-analysis`, not yet merged. `src/secondhands/perception/` holds the `Keypoints` type, the `PoseBackend` interface, the ExecuTorch XNNPACK backend for the exported YOLO11n-pose model, a MediaPipe fallback stub, a subject selector, and a CLI (`just recognize-pose image|video <path>`, `just recognize-pose-camera`); `src/secondhands/analysis/` holds angles, the sit-to-stand and squat counters, the CS-30, 5xSTS, and SLS-01 scorers, the session summary, and `just replay-keypoints <jsonl or video> --protocol 5xsts`. The new `pose` extra in `pyproject.toml` pins `executorch==1.5.1` and `ultralytics`; `uv lock` resolved in seconds with torch 2.14.1 from PyPI, which is CPU-only on macOS.

Two deviations from the briefs, both from measured results. The highest-confidence detection locks onto bystanders in the team recordings, so the selector scores candidates by box area weighted by proximity to the frame centre, supports an optional region of interest, and keeps the chosen person across frames by box overlap (re-acquired after 10 missing frames); every output line carries the chosen box, the candidate count, and the lock state. The leg-drop thresholds from the live browser page (0.55 and 0.85) do not transfer to the COCO joints: the seated-to-standing range measured 0.39 to 0.77 in one recording and 0.48 to 0.86 in the other, so the session normalizes the smoothed leg drop to the running seated minimum and standing maximum and the counter uses fractions of that range (seated below 0.5, standing above 0.75 with the rise stopped). The counters also emit a `stand` event at each full stand, because CS-30 and 5xSTS count stands and the 5xSTS clock stops at the fifth stand before the person sits down. Gaps in tracking hold the last smoothed value for up to one second without changing state, and a longer gap inside a repetition marks it for review with a cue.

Measured on the Mac CPU (Apple silicon, Python 3.12, ExecuTorch 1.5.1 XNNPACK, 640 px input, every frame of the 60 fps recordings): median forward time 57.4 ms on the first recording (453 frames, 1728 by 1116 px, a person found in every frame) and 56.2 ms on the second (701 frames, 681 with the subject); whole-video perception took about 50 and 70 seconds of wall time. Replay results: first recording 5 stands, 5xSTS total 5.55 s from the first seat-off to the fifth stand, sit-to-stand 300, 383, 450, 267, 234 ms, stand-to-sit 283, 283, 250, 267 ms, 4 completed sit-stand-sit cycles because the clip ends during the fifth sit, quality pass; a bystander crosses the foreground during the fifth cycle and the lock held. Second recording 5 stands in 5.23 s, sit-to-stand 117, 200, 466, 416, 467 ms, stand-to-sit 300, 583, 367, 467, 800 ms, quality pass; the participant stands up again at 9.98 s to leave, which the session counts as a sixth stand after the test. No clinician count or stopwatch time exists yet for either clip, so these are counts against the videos, not validated measurements. Tests: `just test-vision` 65 passed and 1 skipped; `ruff check` and `ruff format --check` clean. Updated SH-T-060 (checked) and SH-T-052 (open items listed) in [the plan](plan.md).


## 2026-10-18 — Launch plan to noon and the NPU export recipe

Added [the launch plan](plan.md#launch-plan-submission-at-noon-18-october) at the top of the plan after the steward synced with the team chat: submission by 12:00 Pacific, the settled positioning (MotionVitals, 5xSTS live, clinical trials), the settled models (YOLO11n-pose on XNNPACK, rules authoritative, a small phase classifier as the System 1 model on the NPU, RTMPose as a time-boxed bonus), an hour-by-hour table with owners, and tasks SH-T-087 to SH-T-090. Next free identifiers are SH-T-091, SH-Q-020, and SH-S-039. Added [`experiments/qnn/`](../experiments/qnn/README.md): the export script, model wrapper, build script, native stream source, pinned ARM64 requirements, and the recorded result of the Qualcomm NPU export that ran on the laptop on 2026-10-17 (one QNN delegate, zero CPU nodes, 1.4 ms), copied from the operator's ignored `artifacts\qnn\` folder so the recipe is in Git. The toolchain itself (SDK, ARM64 Python, runner) stays on the laptop. Finding recorded: the ahead-of-time QNN export runs natively on ARM64, not under x64 emulation as the tech stack assumed.

## 2026-10-18 — Tier 0 stood up on the Snapdragon laptop over Tailscale

Recorded the first SecondHands run on the laptop: the Mac reached it over Tailscale with key-based SSH (SH-T-036 done), the checkout at `C:\sh\SecondHands` on `main`, the locked x64 Python 3.12 environment, Bun, `just test-vision`, the dashboard build, both ExecuTorch smoke checks, and the API and UI reached through port forwarding. Numbers and the four laptop quirks (uv's venv launcher fails in SSH sessions, the ExecuTorch Windows wheel ships no `flatc`, winget does not run over SSH, servers outlive the SSH session) are in [the Snapdragon observation](experiments-before-saturday.md#tier-0-on-the-snapdragon-laptop-observation). Updated [the runbook](runbooks/mac-and-snapdragon-development.md#access-the-snapdragon-laptop-over-tailscale) with the verified access procedure and the quirks, [the laptop page](hardware/snapdragon-x-elite.md) with observed hardware facts, [the plan](plan.md#workstream-b--laptop-and-environments) under SH-T-036 and SH-T-051, [HANDOFF](../HANDOFF.md), and `scripts/laptop-setup.ps1` (flatc install and a standard-library venv when run over SSH). The 60-second live run still waits for brief C1; no camera was opened and the NPU was not used. Windows account names and tailnet credentials stay out of Git.

## 2026-10-18 — Interactive system map for the full-stack demo

Added [the offline HTML system flowchart](design/demo-system-flow.html) at the user's request, drawing from the maintained plan, runtime contracts, implementation briefs, positioning analytics, capture/review design, MotionVitals decisions, and handoff. The two diagram views show 12 core systems, four model/runtime/data extensions, and nine build stages; selectable boxes explain inputs, outputs, current evidence, completion checks, and links into the single task plan. Kept the CPU integration path distinct from NPU and post-attempt model work, and retained open clinical, camera, retention, and evidence-weight decisions. An independent Claude requirements review informed the map. Browser checks covered every detail panel, both views, extensions, keyboard tabs, zoom, phone and desktop layouts, offline loading, and print rendering; local links and new content were checked. Updated navigation, source SH-S-038, and the plan. No runtime integration or new performance claim is implied.

## 2026-10-18 — Handoff document added

Added [HANDOFF.md](../HANDOFF.md) at the repository root for teammates, coding agents, and the laptop setup: what the project is now, the sequence of 17 October, the repository map as of this morning, what runs and what does not, how to run the dashboard, the static prototypes, and the checks on a Mac and on the Snapdragon laptop, why GitHub Pages stopped when the repository went private, the open votes and branches, and the rules for agents. Linked from the index. Noted that two team recordings and review screenshots are committed and need a publication decision before the repository is public again.

## 2026-10-18 — Five Times Sit-to-Stand output specification

Saved [the user's 5xSTS output requirements](MotionVitals%20AI/Protocols/five-times-sit-to-stand-outputs.md) as a separate Protocols file and linked it from the index. Preserved cue-to-fifth-full-stand timing, clarified the four intervening descents, and specified missing values, exploratory metrics, QC, and assessment records. The older administration draft still uses fifth seat contact; its reconciliation remains tracked in the plan. No implementation or clinical validation is claimed.

## 2026-10-17 — Tier 0 laptop setup script added and rehearsed

Added [`scripts/laptop-setup.ps1`](../scripts/laptop-setup.ps1) for [brief B6](design/implementation-briefs.md#b6--tier-0-environment-on-the-laptop): tool installation under `C:\sh\tools`, x64 Python 3.12 through uv, clone, locked sync, baseline tests, both ExecuTorch smoke checks, and the UI install, with outputs kept outside Git. Documented it in a new [runbook section](runbooks/mac-and-snapdragon-development.md#set-up-tier-0-on-the-snapdragon-laptop), noted the `.venv` and `C:\sh\tools` layout beside the proposed layout in [the team workflow](runbooks/team-workflow.md#sharing-the-one-snapdragon-laptop), added a pointer in [the handoff](../HANDOFF.md), and recorded the status and the access blocker under SH-T-051 in [the plan](plan.md#workstream-b--laptop-and-environments). Recorded the [Windows x64 rehearsal](experiments-before-saturday.md#tier-0-setup-rehearsal-on-windows-x64-observation) on the experiments page: every step passed on the steward's Intel workstation, which verifies the lock files on Windows x64 and not the laptop. Nothing ran on the Snapdragon laptop; it is unreachable from that workstation because the workstation is not on the tailnet. Changed local links and heading targets were checked. No identifiers were allocated.


## 2026-10-17 — Positioning analytics stack planned

Added [the positioning analytics page](design/positioning-analytics.md) at the user's request: a five-layer plan from MediaPipe capture through ExecuTorch on the NPU, deterministic positioning features and causal filtering, an evidence-weighted decision layer (rules authoritative for count and time; window classifier and Vision-Jev as weighted sources, Jev at zero weight by default because its benchmark answers were uniformly yes at about 41 seconds per image on the laptop CPU), and the measurement table doctors look for behind the 5xSTS, labelled established versus exploratory. Added Workstream J with tasks SH-T-078 to SH-T-085 to [the plan](plan.md#workstream-j--positioning-analytics-and-decision-layer), Questions SH-Q-018 and SH-Q-019 on the new page, source SH-S-037, the direction entry in [Project direction](project.md#established-user-direction), and pointers from the index, design index, tech stack, and capture design. Next free identifiers are SH-T-086, SH-Q-020, and SH-S-038. Changed local links and heading targets were checked; nothing was executed and no clinical, classifier, or NPU result exists.

## 2026-10-17 — Five per-test output specifications

Added separate output specifications in Protocols for TUG, gait speed, two-minute stepping, and both custom balance tasks, following the user's four-part 5xSTS example. Distinguished required outputs from verified implementation, and technical quality from clinical interpretation. The user's new fifth-full-stand endpoint differs from the saved 5xSTS fifth-seat endpoint; reconciliation remains a task in the plan.

## 2026-10-17 — Benchmarks added for all six saved protocols

Added [the benchmark guide](MotionVitals%20AI/Protocols/BENCHMARKS_AND_EXAMPLE_DATA.md) and links from all six instructions. Included published older-adult references, synthetic typical/low/boundary/invalid observations, and completion-only examples for custom balance tasks. Flagged chair-stand protocol compatibility and avoided universal normal/abnormal labels. Clinical adoption and automated validation remain pending.

## 2026-10-17 — Two custom balance tasks documented separately

Saved the user-described [forward knee lift](MotionVitals%20AI/Protocols/custom-forward-knee-lift-balance.md) and [sideways leg lift](MotionVitals%20AI/Protocols/custom-side-leg-lift-balance.md), each with five-second holds on both sides. Distinguished user-specified movements from proposed administration conventions and left the sideways angle unspecified. Neither task is represented as a validated clinical instrument.

## 2026-10-17 — Two-minute step-test instructions saved

Added [the two-minute step-test draft](MotionVitals%20AI/Protocols/two-minute-step-test-protocol.md) using PhenX and RehabMeasures guidance. Specified the anatomical target, right-sided count, rests within a continuous two-minute window, support documentation, and early-stop handling. Camera logic remains proposed and requires manual-reference verification.

## 2026-10-17 — Four-meter gait-speed instructions saved

Added [the standing-start gait-speed draft](MotionVitals%20AI/Protocols/four-meter-gait-speed-protocol.md), including participant instructions, foot-based timing events, faster-valid-trial selection, safety, documentation, and proposed camera checks. Harvard eFrailty guidance was checked; the previously retrieved Look AHEAD PDF could not be re-fetched. No camera validation or clinician sign-off is claimed.

## 2026-10-17 — Timed Up and Go protocol saved

Added [the TUG administration draft](MotionVitals%20AI/Protocols/timed-up-and-go-protocol.md) from the user-requested written instructions, with CDC and RehabMeasures sources. Linked it from the Wiki index. Camera setup is a proposal, not verified automated scoring.

## 2026-10-17 — Presentation and 1 PM readiness draft

Added the [presentation brief](MotionVitals%20AI/PRESENTATION_AND_1PM_READINESS.md) and a linked checklist in the [plan](plan.md#presentation-readiness-by-1-pm). Incorporated the user-selected five demonstration tasks and flagged the fifth-stand versus fifth-seat-contact discrepancy in existing presentation material. The organizer attachment could not be read; its requirements and the deadline date remain unconfirmed. No execution, validation, or submission completion is claimed.

## 2026-10-17 — Main pitch aligned with five-slide demonstration

Replaced the [hackathon pitch guidance](MotionVitals%20AI/04_HACKATHON_PITCH.md) with the user-selected revised copy. It makes the five-slide demo the main presentation, retains the ten-slide narrative as backup, and includes the failure case and device/evaluation evidence in the main demonstration. This updates presentation guidance without claiming demonstrated capabilities or measured results.

## 2026-10-17 — Five Times Sit-to-Stand protocol added

Moved the user-requested [administration protocol](MotionVitals%20AI/Protocols/five-times-sit-to-stand-protocol.md) into the MotionVitals AI Protocols folder and linked it from the Wiki index. The draft cites published rehabilitation guidance; the supplied video was unavailable for direct review. This records a protocol draft, not clinician approval or implemented test behavior.

## 2026-10-17 — Capture and benchmark branch reconciled with main

Preserved both branches' Wiki navigation, change records, tasks, and prototype cards while integrating the MotionVitals decision board, clinical-test library, and Femto Bolt terminology. Updated the [capture design](design/5xsts-camera-assessment.md#scope-and-current-implementation) to distinguish the existing demonstration timing decision from remaining clinical sign-off and adaptation questions, clarify that tracking gaps do not pause the clock, and link final clinical sign-off to the demonstration protocol outcome. No clinical decision was closed by the merge. Claude reviewed the conflict and identifier plan; Python tests, UI tests and build, lint, changed documentation links, and a browser check of the combined navigation passed.

Parallel branches had allocated the same identifiers. Kept the identifiers already on `main` and referenced by the MotionVitals vote. The table below records the incoming branch's corrected allocations; old question anchors remain available in their topic pages. The [plan](plan.md) now reserves task SH-T-078, question SH-Q-018, and source SH-S-037 as the next free identifiers.

| Incoming branch identifier | Maintained identifier and owner |
| --- | --- |
| SH-Q-007, remote benchmark access | [SH-Q-014](model-benchmark/README.md#sh-q-014--remote-model-access) |
| SH-Q-008, 5xSTS clinical protocol and adaptations | [SH-Q-015](design/5xsts-camera-assessment.md#sh-q-015--which-5xsts-protocol-and-adaptations-apply) |
| SH-Q-009, 5xSTS views and tolerances | [SH-Q-016](design/5xsts-camera-assessment.md#sh-q-016--which-camera-view-and-tolerances-are-supported) |
| SH-Q-010, recorded-evidence retention | [SH-Q-017](design/5xsts-camera-assessment.md#sh-q-017--how-long-is-recorded-evidence-kept) |
| SH-T-069, seated-photo collection | [SH-T-077](plan.md#workstream-g--data-validation-and-benchmarks) |
| SH-S-030, seated-photo source record | [SH-S-035](index.md#source-records) |
| SH-S-031, benchmark source record | [SH-S-036](index.md#source-records) |

## 2026-10-17 — Astra mentions changed to Orbbec Femto Bolt

At the user's request, changed the current-state Astra 2 mentions in the [MotionVitals package](MotionVitals%20AI/00_START_HERE.md) (start page, team spec, technical specifications, sources) and on the decision board and [decisions page](motionvitals-decision.md) to Orbbec Femto Bolt. Removed the separate Orbbec Astra option from [the tech stack sensing table and SH-Q-006](design/tech-stack.md#sh-q-006--which-camera-serves-the-demonstration). Added a replacement note to the package's project context. Left historical records unchanged: the conversation archive, this log, source records, the user's original request file, and statements recording the switch from Astra 2.

## 2026-10-17 — MotionVitals package reviewed and decisions opened

Read Szvier's MotionVitals AI package in full and added [the decisions page](motionvitals-decision.md): relation to the build, five items adopted without a vote (protocol precision, failure demonstration, evidence bar, record schema, claim controls), seven Questions SH-Q-007 to SH-Q-013 with recommendations, and open items for the author. Opened [issue #33](https://github.com/SecondHands-AI/SecondHands/issues/33) for the vote, published a decision board with live voting, added a read-only copy to the Pages site, linked the package from the index, added SH-T-069 to the plan, and recorded source SH-S-030.

## 2026-10-17 — Seated-photo collection linked to completed comparison

Updated the [photo collection](test%20images/README.md#coverage-limits) and source SH-S-035 to point to the [completed ten-image model comparison](model-benchmark/README.md). Removed the stale statement that no models had been evaluated, while keeping collection verification distinct from model results and clinical validation. Checked the links during the pre-publication review.

## 2026-10-17 — Patient and doctor concepts implemented as HTML prototypes

Added [GPT Image 2.5 design concepts and responsive HTML views](../docs/5xsts/index.html) for the 5xSTS workflow. The [capture design owner](design/5xsts-camera-assessment.md#html-prototype-observation) records generated-asset provenance, implemented consented capture and local manual review, simulated analysis boundaries, browser retention, and the observed checks. Updated both prototype/Wiki navigation, source SH-S-034, and the task plan. Browser-generated fake media verified capture, camera shutdown, local handoff, review, export and deletion; desktop and phone screenshots were reviewed. No real patient recording, model inference, clinical validation or deployment is claimed.

## 2026-10-17 — 5xSTS reference capture and clinician review

Added [the camera capture and review design](design/5xsts-camera-assessment.md) for the user's requested test video, crossed-arm seated and standing snapshots, and graphical clinician views. Distinguished personal reference acceptance from clinical validation, endpoint comparisons from normal transitions, and movement differences from missing observations. Defined proposed timestamp alignment, review panels, data records, and validation; linked the existing MotionVitals fifth-stand proposal and recorded prototype instruction differences. Updated navigation, [project direction](project.md), related catalog and recording-policy owners, source SH-S-033, and [the plan](plan.md). SH-Q-015 through SH-Q-017 retain protocol, measurement, and retention decisions. Checked the published procedure sources and reviewed the design with Claude; no recordings, implementation, or clinical results were produced.

## 2026-10-17 — Seated-image catalog assessment completed

Completed [the comparison owner](model-benchmark/README.md) with observed findings and the reasons some catalog entries did not perform image inference. Updated SH-T-070, navigation, and source SH-S-036. The [final report](model-benchmark/index.html) preserves spatial predictions, semantic answers, native classification and segmentation summaries, timings, and source provenance. Verified all expected catalog/image dispositions, original-image overlays, ten image loads, desktop and phone layouts, both actual memory-guard calculations, per-model workload labels, and the complete CSV export; browser checks found no console errors. Source and input hashes and public-file privacy checks also passed. Memory estimates, semantic yes frequency, and emitted detections are not accuracy or clinical validation.

## 2026-10-17 — Seated-image comparison method clarified

Checked [the comparison method](model-benchmark/README.md) against the execution harness and both adapters, with an independent Claude review. Recorded spatial thresholds and hip–knee–ankle chains, semantic question and decision rules, preprocessing differences, retained output scope, and timing boundaries. Added per-model image-call workload labels to the reporting tools so one task invocation, four question requests, and shared image/text scoring remain distinguishable. Made planned dtype, available RAM, and estimated memory requirements inspectable for guard-only non-runs, without treating estimates as measured peak use or observed failures. Linked the actual inference sources and clarified partial-answer errors. Execution remains in progress; this change adds no measurements or completion claims.

## 2026-10-17 — Seated-image measurements in progress

Updated [the comparison owner](model-benchmark/README.md) to reflect measured worker records in [the HTML report](model-benchmark/index.html), with current counts owned by [the result snapshot](model-benchmark/results.json). Documented the saved output scope, separate loading and warm-up, image-call timing boundaries, emulated versus native runtimes, and partial-answer errors. Added the assembler link. The full catalog run and review remain in progress; no ground-truth accuracy is claimed.

## 2026-10-17 — Remote benchmark catalog verified

Updated [the comparison owner](model-benchmark/README.md) and source SH-S-036 after authentication and folder access were restored. Resolved SH-Q-014 for access and catalog discovery, and recorded the verified scope: 21 released models, including two text-only entries, plus one proposed, untrained classifier. The ten-image run plans 220 dispositions; verified inference counts and performance results remain pending. Clarified that spatial localization, semantic presence answers, classification, and segmentation require distinct reporting, with no ground-truth or clinical-accuracy claim.

## 2026-10-17 — Remote benchmark folder access restored

Verified the user's permission change by reading the remote project and locating its model-storage folders and `artifacts/model-locations.txt`. Updated [the comparison status](model-benchmark/README.md), [HTML report](model-benchmark/index.html), and source SH-S-036 to distinguish restored folder access from pending SSH/SFTP reauthentication after connection resets. No inventory contents or inference measurements have yet been collected.

## 2026-10-17 — Patient interface concepts for older adults

Added [three patient UI concepts](design/tech-stack.md#patient-ui-concepts), each pairing computer and phone layouts generated through the OpenAI CLI with GPT Image 2.5 Sunburst explicitly selected. Recorded the source requirements, distinct layout priorities, exact [prompts and accessibility targets](../output/images/patient-ui-2026-10-17/prompts.json), adjacent generation receipts, and the third concept's label and legibility refinement. Linked the designs from the index, recorded source SH-S-032, and completed SH-T-071 in the frontend workstream. [Checks](../output/images/patient-ui-2026-10-17/review.json) covered visual wording and controls, PNG dimensions and hashes, JSON parsing, changed local links, Markdown whitespace, and sensitive-content patterns in the created text artifacts. The images are proposals, with illustrative camera status and generated people; they do not establish a chosen design, implemented phone support, clinical validity, or accessibility conformance.

## 2026-10-17 — Seated-image comparison preparation

Prepared [a fixed ten-image selection and comparison method](model-benchmark/README.md) for the requested 22-model remote experiment, preserving image hashes, licenses, and attribution. Added an [offline HTML report](model-benchmark/index.html) and reusable renderer, currently showing pending access and no inference results. Recorded the observed SSH folder-access limitation and distinguished the requested 220 model/image combinations from completed trials. Added navigation and source SH-S-036. No model-performance measurements are claimed.

## 2026-10-17 — Seated-person test images

Added [24 internet-sourced chair photographs](test%20images/README.md) for exploratory image-input checks, with a preview gallery, individual source and license credits, framing notes, and [a manifest](test%20images/manifest.json) containing dimensions and hashes. Recorded the limits of appearance-based selection and the absence of measured heights, weights, or demographic ground truth. Linked the collection from [the Wiki index](index.md) and recorded source SH-S-035. Downloads were decoded and visually reviewed; no model-performance result is claimed.

## 2026-10-17 — Live page counts chair stands from leg drop

The live camera page did not count sit-to-stands from a frontal camera because the two-dimensional knee angle stays near 145° while seated. Changed the chair-stand rule to the leg drop (knee-to-hip height in torso lengths, seated below 0.55, standing above 0.85, both editable in the Clinic view), added knee angles from MediaPipe's three-dimensional world landmarks as the sanity check and for display, and verified the new rule on synthetic frontal poses (two reps counted, a shallow attempt ignored) and the page in headless Chromium. Recorded the finding in [brief D1](design/implementation-briefs.md#d1--analysis-angles-rep-counter-scorers) so the Python engine uses the same signal.

## 2026-10-17 — Leaving the laptop unattended and the Tailscale test

Added to [the Tailscale section of the runbook](runbooks/mac-and-snapdragon-development.md#access-the-snapdragon-laptop-over-tailscale) the steps that keep the laptop reachable overnight (Tailscale run unattended, no sleep on mains, lid action, sshd automatic, lock instead of sign out) and a two-minute connectivity test to run from a Mac before leaving and again from home. The hosted session cannot run the test itself because it is outside the tailnet.

## 2026-10-17 — Workstream issues linked

Created GitHub issues #19 to #26 for workstreams A to G and I in the transferred `SecondHands-AI/SecondHands` repository and linked them from [the plan](plan.md); recorded the new repository address in [the team workflow](runbooks/team-workflow.md#how-we-collaborate-in-git).

## 2026-10-17 — Repository transfer and Pages address

The repository now lives under the `SecondHands-AI` organization. Updated every GitHub Pages link from `davidmoshal.github.io` to `secondhands-ai.github.io` and noted in [the team workflow](runbooks/team-workflow.md#prototypes-and-reference-pages-on-github-pages) that Pages must be re-enabled in the transferred repository.

## 2026-10-17 — Live camera page added to GitHub Pages

Added `docs/live.html`: camera selection, MediaPipe Pose Landmarker (lite) in the browser, skeleton and angle overlay, and the knee-angle hysteresis counter for chair stands and squats in Home and Clinic views, with editable thresholds and a visible runtime badge stating that this is the browser model, not ExecuTorch. Verified in headless Chromium with a fake camera: model load, camera open, set start, no page errors. Linked from the site index, [use cases](use-cases.md), and [the tech stack](design/tech-stack.md#frontend).

## 2026-10-17 — Overall plan by workstream and implementation briefs

Restructured [the plan](plan.md) around nine workstreams (clinical protocols, laptop, perception and NPU, analysis, service and storage, frontend, data and benchmarks, demonstration, documentation) with owners, a dependency graph, and the event timeline; moved the assistive-control phases under a previous-idea section without deleting them; added SH-T-060 to SH-T-067. Added [implementation briefs](design/implementation-briefs.md) with a self-contained specification per engineering task. Linked both from the index and the design index; source SH-S-029.

## 2026-10-17 — Prototypes published through GitHub Pages

Added a `docs/` folder with standalone copies of the Companion, clinic console, architecture, brief, and team workflow pages plus an index, and a GitHub Actions workflow that deploys it to GitHub Pages from `main`. Recorded the site address and the owner-only Pages setting in [the team workflow](runbooks/team-workflow.md#prototypes-and-reference-pages-on-github-pages) and linked the site from [the index](index.md).

## 2026-10-17 — Two-mode Companion prototype linked

Published and linked a second prototype with a Home view for older adults (chair stand, large type, one instruction at a time, read-aloud, contrast, break button, weekly dots) and a Clinic view for clinicians (overlays, rise time, trunk lean, knee extension, symmetry, flags against editable thresholds, baseline comparison, notes), both driven by one simulated sit-to-stand engine with the hip-height and knee-angle rule. Linked from [use cases](use-cases.md) and [the tech stack frontend section](design/tech-stack.md#frontend). The person and camera are drawn, not real footage.
## 2026-10-17 — Tailscale local install status recorded

Added a [local installs table](references/tailscale.md#local-installs) to the Tailscale reference: the Dell laptop is reported installed, and the project owner's Mac was checked and has no Tailscale installation. The install steps stay in [the runbook](runbooks/mac-and-snapdragon-development.md#access-the-snapdragon-laptop-over-tailscale). No connection was tested.

## 2026-10-17 — Team workflow and laptop sharing documented

Added [the team workflow runbook](runbooks/team-workflow.md): project structure with proposed `perception`, `analysis`, `protocols`, and `storage` modules, the separation-of-concerns table with owners, Git collaboration rules, rules for sharing the Tailscale-connected Snapdragon laptop (steward, exclusive camera, proposed paths and ports, environment discipline), and the model acquisition table with ExecuTorch status. Noted the port 8765 conflict between the API and the depth bridge viewer and added SH-T-059. Linked from the index; source SH-S-028.

## 2026-10-17 — Interactive console prototype linked

Published an interactive prototype of the clinic console (live session with simulated skeleton and the real knee-angle hysteresis rep counter, single-leg stance test with live sway and events, progress chart, editable protocol thresholds, device status) and linked it from [use cases](use-cases.md) and [the tech stack frontend section](design/tech-stack.md#frontend). Camera and keypoints in the prototype are simulated; it is a reference for the frontend, not a measurement.

## 2026-10-17 — Use cases, ownership, and project brief

Added [use cases and team ownership](use-cases.md): the clinician-owned protocol principle, the use-case catalog with conditions (clinical assessment, rehabilitation, field sobriety support, private skin screening, assistive control, other settings), the protocol template, engine benchmarks, the proposed ownership map, reach to phones, and privacy rules. Published a companion project brief with process and interface sketches and linked it. Added the direction to [Project direction](project.md#established-user-direction), SH-T-057 and SH-T-058 to [the plan](plan.md#dependencies-and-order), navigation in [the index](index.md), and source SH-S-027. Thresholds are placeholders until the clinicians supply them.
## 2026-10-17 — Candidate skeletal medical tests listed

Added [ten candidate tests](requirements/skeletal-medical-tests.md) that a body-pose camera can time, count, or measure: one-leg stance, four-stage balance, Timed Up and Go, gait speed, two chair-stand tests, heel-to-toe walk, functional reach, active range of motion, and the two-minute step test. Linked the list from the index, [Project direction](project.md#established-user-direction), the [fitness-tracker scope](design/tech-stack.md#what-the-product-does), and the [field sobriety example](requirements/field-sobriety.md). Recorded source SH-S-026. No test was selected, implemented, or validated.

## 2026-10-17 — On-device advantages recorded

Added [the on-device advantages](requirements/on-device.md) from the user's two reasons: private images from a home medical test, such as a patient in pajamas, stay on the machine, and the camera can run without a network. Linked the page from the index, [Project direction](project.md#established-user-direction), [storage and privacy](design/tech-stack.md#storage-and-privacy), and the [field sobriety example](requirements/field-sobriety.md). Recorded source SH-S-025. No privacy audit or offline session was run.

## 2026-10-17 — Field sobriety example added

Added [the field sobriety example](requirements/field-sobriety.md) after the user asked for a driving-under-the-influence test as another example. The page limits the camera to visible walk-and-turn and one-leg-stand movements and states that the software does not determine impairment. Linked it from the README, the Wiki index, [Project direction](project.md#established-user-direction), and the [tech-stack document map](design/tech-stack.md#document-map-for-the-team). Recorded source SH-S-024. The fitness tracker remains the hackathon direction. No test was implemented or recorded.

## 2026-10-17 — RTMPose-family skeletal tracking references

Added source-checked pages for [RTMPose](references/models/rtmpose.md), [RTMO](references/models/rtmo.md), [RTMW](references/models/rtmw.md), [RTMW3D](references/models/rtmw3d.md), and [SimCC](references/models/simcc.md), and linked them from [the model index](references/models/index.md#skeletal-tracking-leads). The supplied summary's citation redirects were not used. Author benchmarks stay labeled as author-reported, including the RTMPose whole-body result of 67.0% AP and the later RTMW-l result of 70.1 AP. The Snapdragon 865 phone figure is distinguished from the Dell Snapdragon X Elite laptop. Updated navigation, [SH-Q-001](project.md#sh-q-001--model-and-runtime-selection), and source SH-S-023. Linked the existing [pose-candidate comparison](references/models/pose-candidates.md). No model was installed or run.

## 2026-10-17 — Tailscale invitation recorded

Added the user-supplied invitation and reported availability to [the Tailscale reference](references/tailscale.md). Linked the existing [runbook access procedure](runbooks/mac-and-snapdragon-development.md#access-the-snapdragon-laptop-over-tailscale), documented the invitation's public visibility if published, and added navigation and source SH-S-022. No invitation acceptance or remote connection test was performed.

## 2026-10-17 — Pose candidates and Qualcomm handoff added

Added [pose model candidates and the Qualcomm handoff](references/models/pose-candidates.md) after Qualcomm staff recommended RTMPose: a comparison of RTMPose, YOLO-pose, RTMO, MediaPipe Pose, HRNet/LiteHRNet, Posenet, MoveNet, and ViTPose with their ExecuTorch routes and NPU evidence, what needs training, and the handoff pack. Added the untested `experiments/qnn_export_pose.py` recipe, a Qualcomm section and RTMPose row in [the tech stack](design/tech-stack.md#working-with-the-qualcomm-engineer), a pointer from [the model index](references/models/index.md), SH-T-056 in [the plan](plan.md#dependencies-and-order), and source SH-S-021. No conversion was run.

## 2026-10-17 — Tailscale access procedure added

Added [the Tailscale access section](runbooks/mac-and-snapdragon-development.md#access-the-snapdragon-laptop-over-tailscale) to the runbook with the user-reported laptop name `qcworkshop27.tail2122cc.ts.net`, Windows OpenSSH Server setup, Mac connection and port-forwarding commands, and the Tailscale SSH limitation on Windows. Updated SH-T-036 in [the plan](plan.md#snapdragon-deployment), [Project direction](project.md#established-user-direction), [the laptop page](hardware/snapdragon-x-elite.md#deployment-checks), and source record SH-S-020. The procedure is documentation-derived; no connection has been tested.

## 2026-10-17 — Fitness tracker confirmed as the project direction

Recorded the user's confirmation that the camera-based fitness tracker is the project and the assistive-control pages are a previous idea awaiting the team's update. Resolved SH-Q-005 in [the tech stack](design/tech-stack.md#sh-q-005--how-does-the-movement-tracker-relate-to-secondhands) with its alternatives preserved, re-scoped SH-T-048 in [the plan](plan.md#dependencies-and-order) to the Wiki update, added the decision to [Project direction](project.md#established-user-direction), pointed [the index](index.md) at the tracker first, and added superseded notices to [the proposal](proposal.md) and the README. No older page was rewritten.

## 2026-10-17 — YOLO pose ExecuTorch export recorded

Added [the YOLO pose ExecuTorch export observation](experiments-before-saturday.md#yolo-pose-executorch-export-observation) from the new locked `experiments/yolo_pose_executorch.py` check, its [runbook section](runbooks/mac-and-snapdragon-development.md#run-the-yolo-pose-executorch-export-check), and the `just smoke-yolo-pose-executorch` recipe. Updated [the tech stack](design/tech-stack.md) perception, plan, and evidence text, noted the React and Bun frontend direction from the unmerged `dm/react-ui` branch, checked SH-T-050 in [the plan](plan.md#dependencies-and-order), and revised source SH-S-019. The run was in a Linux x86-64 container; Mac, laptop, and NPU execution remain unverified.

## 2026-10-17 — Movement tracker tech stack proposed

Added [the movement tracker tech stack](design/tech-stack.md) for the user's camera-based fitness tracker request: article-to-feature mapping, sensing options for the available cameras, YOLO-pose through ExecuTorch with MediaPipe and Qualcomm AI Hub fallbacks, deterministic rep counting plus a small trained ExecuTorch classifier, three runtime tiers on Windows ARM64 with a checked package-availability table, the WebSocket interface contract, a document map for the requirements, design, and frontend teammates, a two-day plan, and risks. Opened SH-Q-005 (relation to SecondHands) and SH-Q-006 (demonstration camera). Added Phase 9 tasks SH-T-048 to SH-T-055 to [the plan](plan.md#dependencies-and-order), a direction entry in [Project direction](project.md#established-user-direction), pointers from [the design index](design/index.md), [the laptop page](hardware/snapdragon-x-elite.md#deployment-checks), and [the runbook](runbooks/mac-and-snapdragon-development.md#windows-arm64-compatibility-limit), and source record SH-S-019. Nothing ran on the laptop; the Mayo article page could not be fetched.
## 2026-10-17 — Local depth bridge setup documented

Created [the MS-09 / Femto Bolt setup summary](setup/ms-09-femto-bolt-bridge.md) in the user-requested `setup` folder. Reviewed the earlier local session and saved installation/test evidence to explain the SDK failure, direct capture bridge, depth decoding, person-position application, and launch procedure. Preserved the initial successful checks and a later capture timeout as separate observations. Updated navigation, source SH-S-018, [hardware findings](hardware/femto-bolt.md), [deployment hardware](hardware/snapdragon-x-elite.md), [project evidence limits](project.md#implementation-and-evidence-limits), and [task status](plan.md). No camera tests were rerun, no application integration was performed, and no private recordings or calibration files were copied into Git.

## 2026-10-17 — React and Bun dashboard migration

Recorded the user-approved replacement of Vue with React and pnpm with Bun in [Project direction](project.md#development-setup), [runtime stack](design/runtime-stack.md), and [recognition design](design/recognition-and-triggers.md). Updated [runbook commands](runbooks/mac-and-snapdragon-development.md), SH-T-047 in [the plan](plan.md#ui), source SH-S-017, and [migration evidence](experiments-before-saturday.md#react-and-bun-migration-observations). Historical Vue checks remain labeled as earlier results. Issue #11 tracks the requested migration; Windows and physical-camera checks remain open.

## 2026-10-17 — Event backers recorded

Added GitHub, Meta, and Qualcomm to [the judging page](hackathon/judging-criteria.md#event-backers), following the user's identification and the logos visible in the supplied photograph. No specific sponsorship roles or commitments are inferred.

## 2026-10-17 — Judging criteria recorded

Added [judging criteria](hackathon/judging-criteria.md) from the user-supplied attendee-guide photograph: five criteria totaling 100 points. Preserved the visible wording and weights without reconstructing hidden descriptions. Linked the page from the index and presentation task, recorded source SH-S-016, and resolved the earlier rubric gap in [the Compute summary](hackathon-compute.md). The source page could not be retrieved through the web tool; the photograph was not added to Git.

## 2026-10-17 — Tailscale setup assigned

Created [issue #9](https://github.com/davidmoshal/SecondHands/issues/9) for Tailscale and Mac-to-Windows command access on the Dell Snapdragon laptop, assigned to Vishwa's collaborator account `theja2289`. Updated existing SH-T-036 in [the plan](plan.md#snapdragon-deployment), [project direction and account mappings](project.md), and source SH-S-015. Installation and connection testing remain open.

## 2026-10-17 — Clinical application ownership confirmed

Recorded Kate's clinical application role in [Project direction](project.md#established-user-direction), created [issue #7](https://github.com/davidmoshal/SecondHands/issues/7), and linked the work from [the plan](plan.md#team-coordination). Updated source record SH-S-014 and the owner-account context. Presentation ownership remains unconfirmed; no clinical requirements or findings were established by this assignment.

## 2026-10-17 — Browser-based 3D room demonstration added

Recorded the user's [3D room direction](project.md#established-user-direction) and created [issue #6](https://github.com/davidmoshal/SecondHands/issues/6) for David and Vishwa. Added linked work in [the plan](plan.md#ui) for a gesture/facial-command light response and optional Quest 2 viewing through WebXR, without an Android SDK. Recorded source SH-S-013. Existing physical-control work remains separate; no 3D implementation or headset compatibility is claimed.

## 2026-10-17 — Deployment laptop processor recorded

Added the [Dell Snapdragon hardware page](hardware/snapdragon-x-elite.md) with the user's exact X1E80100/Oryon processor description and reported 3.42 GHz speed. Separated those supplied details from unknown RAM, OS build, runtime versions, and untested deployment behavior. Linked the page from the index, device-configuration task, and Femto Bolt procedure. No hardware inspection or performance test was performed.

## 2026-10-17 — Femto Bolt selection and team work items

Replaced the current Astra 2 hardware choice with [Orbbec Femto Bolt](hardware/femto-bolt.md), following the user's revised direction. Added the Windows laptop-first, Dell Snapdragon-second procedure with current SDK evidence and explicit architecture limits. Updated the proposal, README, project direction, Compute hardware reference, navigation, source records, and [plan](plan.md#team-coordination). Created five GitHub coordination issues for stack, hardware, models, UI, and presentation. Recorded unconfirmed account mappings and Kate's proposed presentation ownership as linked Questions. No Astra-specific capture code existed to move, and no hardware connection was tested.

## 2026-10-17 — Additional local model experiments

Added isolated, locked image experiments and root just commands for Laya Vision, Mapika Decider Vision, and SmolVLM. Updated [model references](references/models/index.md), [observed results](experiments-before-saturday.md#decision-model-image-observations), [runbook commands](runbooks/mac-and-snapdragon-development.md#run-the-other-three-image-models), [runtime boundaries](design/runtime-stack.md), Project direction, source record SH-S-010, and [the task plan](plan.md#models). The records distinguish successful execution, model mistakes, dependency failures, and unresolved work. Added the user-requested `wait-what-dm` and `caveman` pointers to [repository governance](../AGENTS.md#communication-and-documentation-skills). Personal recordings remain outside Git; the new model runners do not yet supply the dashboard or execute through ExecuTorch.

## 2026-10-17 — Task plan reorganized by topic and phase

Reworked [the existing plan](plan.md) at the user's request into Mac foundation, models, recognition features, UI, design/ExecuTorch, comparison, Snapdragon deployment, and physical demonstration phases. Preserved earlier task identifiers and evidence limits, added explicit remaining model integrations and feature follow-ups, and removed governance/personal-name cleanup from the task list. Checked tasks distinguish implemented exploration from untested real-camera, participant, and target-device behavior. Updated navigation and source record SH-S-009; no application behavior changed.

## 2026-10-17 — Approved exploration dashboard implemented

Implemented the user-approved dashboard through a subagent and reconciled the [design](design/recognition-and-triggers.md), [runtime stack](design/runtime-stack.md), [Project direction](project.md#live-exploration-dashboard), source record SH-S-008, and SH-T-025 in [the task plan](plan.md#project-setup). Added [startup and interaction steps](runbooks/mac-and-snapdragon-development.md#run-the-live-exploration-dashboard). [Observed checks](experiments-before-saturday.md#dashboard-implementation-observations) record 33 Python tests, two transport tests, Vue type checking/build, native MediaPipe execution on public images, and parent source/browser review. The docs distinguish implemented deterministic triggers and frozen comparison from future decision-model inference. Real-camera, participant accuracy, remote operation, and Windows remain untested. Current personal-name checks remain clear; no Git history was rewritten.

## 2026-10-17 — Design approved and personal-name check repeated

Recorded the user's approval of the reviewed wording and explicit subagent implementation request in [the design](design/index.md), [Project direction](project.md#established-user-direction), source record SH-S-008, and SH-T-025 in [the task plan](plan.md#project-setup). Rechecked current repository content for the requested personal names and reviewed prose candidates for other names. The requested names were already absent from prose after the earlier redactions; working repository and technical source links remain. No further captured text was changed and no Git history was rewritten. Implementation evidence will be recorded separately after verification.

## 2026-10-17 — Recognition design and local ExecuTorch check

Added [system design](design/index.md) at the user's request: continuous recognition versus command triggers, proposed calibration/state transitions, dashboard exploration modes, package boundaries, and the reviewed [runtime stack](design/runtime-stack.md). Recorded the user's five-candidate Mac exploration and mixed-runtime preference separately from proposed product behavior and unresolved organizer acceptance. Added `just smoke-executorch` with a standalone script lock; the [observed Mac check](experiments-before-saturday.md#executorch-cpu-smoke-observation) verifies export, XNNPACK delegation, `.pte` loading, and agreement with PyTorch on 12 synthetic inputs. Updated the [runbook](runbooks/mac-and-snapdragon-development.md#run-the-executorch-cpu-smoke-check), project direction, model-index navigation, source records, and SH-T-024/SH-T-005 in [the task plan](plan.md). This is not a trained gesture model, implemented trigger policy, or target-PC result.

## 2026-10-16 — First MediaPipe Python baseline implemented

Implemented the user-requested Face Landmarker and Gesture Recognizer baseline through a subagent, with explicit checked model downloads, image and bounded camera CLIs, structured outputs, and focused tests. Updated [Project direction](project.md#mediapipe-baseline), the [model references](references/models/index.md), the [runbook](runbooks/mac-and-snapdragon-development.md#run-mediapipe-face-and-hand-recognition), and SH-T-023 in [the task plan](plan.md#project-setup). [Dated observations](experiments-before-saturday.md#mediapipe-baseline-observations) record the real image smoke checks, 10 passing tests with local models, and the limits of the evidence. Camera use, Windows, comparative accuracy, and Vue integration remain untested or unimplemented.

## 2026-10-16 — Public-repository privacy policy applied

Applied the user-approved [public repository rule](../AGENTS.md#public-repository-content) and linked the Wiki convention to that owner. Replaced team names with role labels and removed private conversation links and identifiers from the public archive and source record. Marked the redactions and retained the technical exchange content. Updated the model reference's source description and SH-T-022 in [the task plan](plan.md#project-setup). Targeted current-file scans passed; this was not a full secret or history audit. Earlier Git commits retain the original archive and have not been rewritten.

## 2026-10-16 — Local development tasks added

Added the root [justfile](../justfile) for the four commands the user confirmed working, plus combined setup and task listing. Updated [the development runbook](runbooks/mac-and-snapdragon-development.md#try-the-existing-scaffold-on-the-mac) to use the shortcuts and retain the Windows ARM64 dependency limit. Recorded verification under SH-T-021 in [the task plan](plan.md#project-setup). Recipe execution is verified on the Mac except for UI startup, whose command was checked by dry run; Windows execution remains untested.

## 2026-10-16 — Mac and Snapdragon development runbook added

Created [the development runbook](runbooks/mac-and-snapdragon-development.md) from the user-approved workflow explanation. Consolidated installation and check commands from [Project direction](project.md#development-procedure), while retaining package responsibilities and observed verification there. Recorded the separate checkouts and environments, Git workflow, T3 execution context, and current lockfile's Windows ARM64 PyTorch limitation. Updated [navigation and source records](index.md) and SH-T-020 in [the task plan](plan.md#project-setup). The Windows and remote-connection procedures remain untested.

## 2026-10-16 — Model references added

Added [the model reference index](references/models/index.md) and detail pages for the five recommended starting candidates supplied by the user. Reviewed the full captured conversation for other model mentions, including HSEmotion in the older quoted ranking; retained additional leads and distinguished deferrals from exclusions. Updated the [source records](index.md#source-records), [model-selection Question](project.md#sh-q-001--model-and-runtime-selection), experiment context, and SH-T-019 in [the task plan](plan.md#reference-review). The archive is unchanged. Historical technical claims remain unverified except where a primary-source check is explicitly stated; no models were installed or evaluated.

## 2026-10-16 — Python and UI project configured

Updated [Project direction](project.md#development-setup) with Python and Vue package responsibilities, setup commands, implementation limits, and observed Mac verification. Recorded the user's built-in-camera-first decision, with Astra 2 and a phone camera as optional inputs. Updated SH-T-003 and recorded completed setup as SH-T-018 in [the task plan](plan.md). Linked development instructions from the repository README and [Wiki index](index.md). No camera, recognition model, browser interaction, or Windows execution was tested.

## 2026-10-14 — Compute Track guide reviewed

Added [the Compute Track summary](hackathon-compute.md) from the current hackathon repository and public event pages, with pinned repository references and explicit evidence limits. Placed the hackathon link at the top of [the Wiki index](index.md). Updated [Project direction](project.md) and SH-T-001 in [the task plan](plan.md) to distinguish verified source statements from unresolved organizer and hardware questions. No runtime tests, organizer contact, or full docaudit were performed.

## 2026-10-14 — Task plan established

Created the user-requested [task plan](plan.md) with ordered preparation, Compute PC verification, demonstration integration, and optional experiment tasks. Each task states its expected completion evidence; no task is marked complete. Updated [repository governance](../AGENTS.md), [Wiki conventions](AGENTS.md), and [navigation](index.md) to make this the single task-tracking owner and linked it from the [experiment page](experiments-before-saturday.md).

## 2026-10-14 — Pre-Saturday experiments extracted

Created [Experiments before Saturday](experiments-before-saturday.md) from the user-supplied review: three-model Mac comparison, 30–50 observations from two volunteers, seven measurements, proposed responsibilities, and Saturday follow-up. Confirmed that the selected source section matches the existing archive. Replaced the duplicated comparison summary in [Project direction](project.md) with a link and updated [navigation and source records](index.md). This records a proposed plan, not experiment results or confirmed assignments.

## 2026-10-14 — Current proposal recorded

Preserved the user-supplied [current proposal](proposal.md) in full. Updated [Project direction](project.md) to identify it as current, record the Astra 2 difference from the earlier camera-only direction, and clarify the remaining model/deployment Question. Added the proposal to [navigation and source records](index.md). Technical and market-size claims were not independently verified; the historical conversation archive is unchanged.

## 2026-10-14 — Governance adoption

Adapted the ownership and maintenance structure reviewed in `au2604-auction-legacy` (`AGENTS.md`, `Wiki/AGENTS.md`, `Wiki/index.md`, and the update and consolidation sections of its maintenance runbook). The shared `docs-governance-dm` skill remains the method owner; auction-specific rules and tooling were not adopted.

Established [repository governance](../AGENTS.md), [Wiki conventions](AGENTS.md), and [the index with source records](index.md). Moved the existing project context from root guidance into [Project direction](project.md), with explicit evidence limits and an unresolved model/runtime Question. [CLAUDE.md](../CLAUDE.md) now contains only `@AGENTS.md`.

The [conversation archive](SecondHands-conversation.md) remains unchanged. This change does not claim complete incorporation of that source or verification of its technical claims. No full docaudit was run.
