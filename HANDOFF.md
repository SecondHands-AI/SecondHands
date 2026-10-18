# SecondHands handoff

**Written 2026-10-18, early morning, from the cloud session that set up the tracker direction.** Read this first if you are a teammate picking up the project on your own machine, a coding agent working from a fresh checkout, or the person setting up the Snapdragon laptop. It says what the project is now, what happened on 17 October, what runs today, how to run it, what happened to the published web pages, and what is open. The Wiki remains the source of truth; this page points into it.

## What the project is now

SecondHands is an on-device movement assessment platform: a camera, a Snapdragon X Elite laptop, and ExecuTorch turn a standardized movement test into a measured, reviewable result without sending frames anywhere. The first test is a chair stand (sit-to-stand). Clinicians on the team define the protocols and thresholds; engineers build the engine; a pose model runs through ExecuTorch; deterministic rules count and score; a service streams results to two views, a large-type participant view and a detailed clinician view.

Two framings exist and a vote is open on which one leads the pitch: the broad clinical platform in [Wiki/use-cases.md](Wiki/use-cases.md), and Szvier's "MotionVitals AI" positioning for pharmaceutical trials in [Wiki/MotionVitals AI/](Wiki/MotionVitals%20AI/00_START_HERE.md). They share one engine. See [the decisions page](Wiki/motionvitals-decision.md) and [issue #33](https://github.com/SecondHands-AI/SecondHands/issues/33). The original assistive-control idea (gestures switching lamps) is kept as an extension; its code (capture, MediaPipe face and hand recognition, the trigger engine, the React dashboard) is reused.

## What happened on 17 October, in order

1. Morning: the repository held the assistive-control project. The user asked for a tech stack for a camera-based fitness tracker on the Snapdragon laptop with ExecuTorch. [Wiki/design/tech-stack.md](Wiki/design/tech-stack.md) was written: layers, runtime tiers on Windows ARM64, the WebSocket message contract, a team document map.
2. A YOLO11n-pose model was exported to ExecuTorch 1.5.1 and verified against PyTorch (`just smoke-yolo-pose-executorch`). Recorded in [the experiments page](Wiki/experiments-before-saturday.md#yolo-pose-executorch-export-observation).
3. The user confirmed the tracker as the project direction. The proposal and README carry superseded notices.
4. Tailscale on the laptop (`qcworkshop27.tail2122cc.ts.net`) and the access procedure went into [the runbook](Wiki/runbooks/mac-and-snapdragon-development.md#access-the-snapdragon-laptop-over-tailscale).
5. Qualcomm staff recommended RTMPose. [Wiki/references/models/pose-candidates.md](Wiki/references/models/pose-candidates.md) compares models and holds the handoff pack for the Qualcomm engineer; `experiments/qnn_export_pose.py` is an untested NPU export recipe.
6. The use cases, clinician-owned protocol template, ownership map, team workflow (shared laptop rules, ports, model table), the plan by workstream, and per-task implementation briefs were written. Issues #19 to #26 were created, one per workstream.
7. Prototypes were published: an architecture walkthrough, a project brief, a clinic console, a two-mode Companion (Home and Clinic views), and a live page that runs MediaPipe Pose in the browser on the viewer's own webcam with the same counting rule. The `docs/` folder and a GitHub Pages workflow were added.
8. The repository moved from `davidmoshal/SecondHands` to the `SecondHands-AI` organization. Access broke twice during the move and was restored by installing the Claude GitHub App on the new owner. Pages worked while the repository was public.
9. A counting bug was found and fixed: from a frontal camera the two-dimensional knee angle stays near 145° while seated, so the live page now counts chair stands from the leg drop (knee-to-hip height in torso lengths) with 3D knee angles as a check. [Brief D1](Wiki/design/implementation-briefs.md#d1--analysis-angles-rep-counter-scorers) records the finding for the Python engine.
10. Evening: Szvier's MotionVitals package arrived; it was reviewed and seven decisions were put to the team. David added a clinical performance-test library page and a model benchmark; Jacqueline added a 5xSTS camera assessment design, a positioning analytics plan, a seated-image test set, and a 5xSTS patient and clinician HTML prototype under `docs/5xsts/`.
11. The repository was made private again. Pages stopped serving as a result (see below).

## Repository map, as of `main` this morning

| Path | What it is | Owner page |
| --- | --- | --- |
| `AGENTS.md`, `Wiki/AGENTS.md` | Governance: ownership, Questions, public-repository rules, log discipline. Read before editing anything. | themselves |
| `Wiki/index.md` | Entry point to all maintained knowledge and the source records | itself |
| `Wiki/plan.md` | The single task list, by workstream A to I, with owners, dependencies, timeline, and the previous-idea tasks at the end | itself |
| `Wiki/design/implementation-briefs.md` | One self-contained specification per engineering task (C1 perception, D1 analysis, D2 protocols, E1 service and storage, F1 views, G1 to G3 data and benchmarks, H demo, I docs) | itself |
| `Wiki/design/tech-stack.md` | Architecture, runtime tiers, the three WebSocket messages (`pose`, `rep_event`, `session_summary`), document map | itself |
| `Wiki/design/5xsts-camera-assessment.md`, `Wiki/design/positioning-analytics.md` | Jacqueline's 5xSTS workflow and the positioning analytics plan, with Questions SH-Q-015 to SH-Q-019 | themselves |
| `Wiki/use-cases.md`, `Wiki/motionvitals-decision.md` | Use-case catalog and protocol template; the MotionVitals comparison and Questions SH-Q-007 to SH-Q-013 | themselves |
| `Wiki/runbooks/team-workflow.md` | Project structure, separation of concerns, Git rules, sharing the laptop, ports, model acquisition table | itself |
| `Wiki/runbooks/mac-and-snapdragon-development.md` | Commands: setup, dashboard, model checks, Tailscale access, leaving the laptop unattended | itself |
| `Wiki/MotionVitals AI/` | Szvier's package: product, evidence and regulatory, technical spec, pitch, roadmap, sources, ROI model | Szvier |
| `Wiki/model-benchmark/`, `Wiki/test images/` | David's seated-image model comparison and the public seated test photographs with a manifest | David |
| `src/secondhands/` | Python package: `capture/` (OpenCV camera), `recognition/` (MediaPipe face and hand), `decisions/` (trigger engine), `api/` (FastAPI loopback service and WebSocket session), `training/` (empty). The tracker modules `perception/`, `analysis/`, `protocols/`, `storage/` are specified in the briefs and not yet written. | briefs |
| `ui/` | React 19, TypeScript, Vite, Bun: the recognition dashboard from the assistive-control phase (face and hand signals, mappings, calibration, simulated lamp). The tracker's Home and Clinic views are not in it yet (brief F1). | David |
| `docs/` | Static pages served by GitHub Pages: `index.html`, `live.html` (webcam plus in-browser MediaPipe Pose with the counting rule), `companion.html`, `console.html`, `architecture.html`, `brief.html`, `workflow.html`, `decisions.html`, and Jacqueline's `5xsts/` patient and clinician prototype with its own `serve.mjs` | this page and the Wiki pages they mirror |
| `experiments/` | Locked, isolated scripts: `yolo_pose_executorch.py` (verified), `qnn_export_pose.py` (untested), `executorch_cpu_smoke.py`, the three decision-model image experiments | experiments page |
| `output/` | Jacqueline's review screenshots and generated concept images for the 5xSTS prototype (about 24 MB, committed) | Jacqueline |
| `videos/` | Two chair-stand recordings of team members (about 15 MB, committed on 17 October) | see the note below |
| `artifacts/`, `data/` | Ignored; models, exported `.pte` files, SQLite, recordings | nobody |

**Note on committed recordings.** [The public-repository rules](AGENTS.md#public-repository-content) keep raw camera recordings out of Git unless the exact content is approved for publication. The two files under `videos/` and the review screenshots under `output/` were committed by their own subjects while the repository was private. Before the repository is made public again, the team should decide to keep them (explicit approval recorded in the Wiki), move them to ignored `data/` with a pointer, or remove them from history. Removing from history needs separate approval and a force-push; do not do it casually.

## What runs today, and what does not

Runs and is verified: the React recognition dashboard against the Python service on a Mac; MediaPipe face and hand recognition; the trigger engine; the YOLO11n-pose ExecuTorch CPU export and its numerical check; the live browser page with camera, pose, and counting; the static prototypes; Jacqueline's 5xSTS prototype served locally; the Femto Bolt depth bridge on the laptop (separate application, documented in [Wiki/setup/ms-09-femto-bolt-bridge.md](Wiki/setup/ms-09-femto-bolt-bridge.md)).

Not yet done: any SecondHands Python code on the laptop; the camera choice on the laptop; the perception, analysis, protocol, storage, and tracker-session modules; the Home and Clinic views in the React app; the clinicians' protocol files; the NPU export; recordings for calibration and the window classifier; benchmarks on the laptop; a demo rehearsal.

## How to run things on a Mac or Linux machine

Prerequisites: Python 3.12, [uv](https://docs.astral.sh/uv/), [Bun](https://bun.sh) 1.4 or newer, [just](https://github.com/casey/just), Node 22 or newer for Jacqueline's preview server, Git.

**The recognition dashboard (the assistive-phase UI, the only React app today):**

```sh
just setup-dashboard            # uv sync with the vision and dashboard extras, bun install
just download-mediapipe-models  # face and hand bundles into artifacts/mediapipe
just dev-api                    # FastAPI on 127.0.0.1:8765, in one terminal
just dev-ui                     # Vite on 127.0.0.1:5173, proxying /api, in another
```

Open `http://127.0.0.1:5173`. It shows face blendshapes, hand gestures, mapping controls, calibration, and a simulated lamp. It is not the tracker UI; brief F1 adds the tracker views to this app.

**The tracker prototypes (static pages, no backend):**

```sh
python3 -m http.server 8080 --directory docs
```

Then `http://localhost:8080/live.html` for the webcam page (allow the camera; works over `localhost` without HTTPS), `companion.html`, `console.html`, `decisions.html`, and `index.html` for the list. For Jacqueline's 5xSTS patient and clinician prototype:

```sh
node docs/5xsts/serve.mjs       # http://localhost:4317/
```

**Model and framework checks:**

```sh
just smoke-executorch            # untrained network through ExecuTorch, the original smoke test
just smoke-yolo-pose-executorch  # exports yolo11n-pose to a .pte and compares with PyTorch; downloads ~500 MB of packages on first run
just test-vision                 # Python tests
just test-dashboard              # Python tests plus the UI tests and build
```

## How to run things on the Snapdragon laptop

The laptop runs Windows 11 ARM64. Use the steps in [the team workflow](Wiki/runbooks/team-workflow.md#sharing-the-one-snapdragon-laptop) and [brief B6](Wiki/design/implementation-briefs.md#b6--tier-0-environment-on-the-laptop); as of the night of 17 October, steps 1 to 6 below are done and verified from the steward's Mac: the checkout is at `C:\sh\SecondHands`, the x64 environment, Bun, the tests, both ExecuTorch smoke checks, and the two servers all pass, with numbers and four laptop quirks in [the Snapdragon observation](Wiki/experiments-before-saturday.md#tier-0-on-the-snapdragon-laptop-observation). Step 7, the live camera run, waits for brief C1. `scripts/laptop-setup.ps1` reproduces steps 2 to 4 and keeps numbers under `C:\sh\runs\`; see [the runbook section](Wiki/runbooks/mac-and-snapdragon-development.md#set-up-tier-0-on-the-snapdragon-laptop). Tools are installed per Windows account: use the steward's account with your own SSH key, do not install a second Python.

1. Reach it over Tailscale: `ssh <windows-account>@qcworkshop27.tail2122cc.ts.net` from a Mac, Termius on an iPad, or Windows App for a desktop. Setup and the overnight checklist are in [the runbook](Wiki/runbooks/mac-and-snapdragon-development.md#access-the-snapdragon-laptop-over-tailscale).
2. Install the **x64** build of Python 3.12, uv, Bun, Git, and just. Tier 0 runs under x64 emulation because ExecuTorch and OpenCV have no Windows ARM64 wheels; PyTorch does, but the emulated process is the one where every package exists.
3. Clone `https://github.com/SecondHands-AI/SecondHands` to the agreed path (proposed `C:\sh\SecondHands`), then `uv sync --locked --extra vision --extra dashboard` and `bun install --cwd ui --frozen-lockfile`.
4. Run `just smoke-yolo-pose-executorch` first; it proves ExecuTorch on the device and writes the `.pte`.
5. Run `just dev-api` and `just dev-ui` in two sessions. Ports: 8765 for the API and 5173 for the UI. The depth bridge viewer also uses 8765; set `SECONDHANDS_API_PORT` for both `just dev-api` and `just dev-ui` to move the API (SH-T-059). Jacqueline's preview server uses 4317.
6. From your own computer, forward the ports and open the dashboard: `ssh -L 5173:127.0.0.1:5173 -L 8765:127.0.0.1:8765 <windows-account>@qcworkshop27.tail2122cc.ts.net`, then `http://localhost:5173`.
7. Record frames per second, latency, memory, and the exact versions on [the experiments page](Wiki/experiments-before-saturday.md); that is SH-T-051.

The camera is exclusive: announce in the team chat before opening it. Only the steward changes the laptop's environments.

## What happened to the web pages

The prototypes were published two ways. First as private claude.ai artifacts (links in the Wiki pages that mention them; they require sharing). Second as GitHub Pages from the `docs/` folder through `.github/workflows/pages.yml`, at `https://secondhands-ai.github.io/SecondHands/`. Pages was live on the evening of 17 October while the repository was public under `SecondHands-AI`.

The repository is now private. GitHub Pages does not publish from a private repository on a free organization plan, so every page under that address returns 404 until one of these happens: the repository is made public again (the workflow redeploys on its own); or a small public repository named `secondhands-ai.github.io` is created for the `docs/` folder alone and the pages are synced there; or the team accepts local-only viewing with the commands above. The decision board on claude.ai still works for people it is shared with.

## Decisions and open work

- **Votes open in [issue #33](https://github.com/SecondHands-AI/SecondHands/issues/33)** on seven points (pitch positioning, primary protocol, model, the participant view, evidence bar, submission name, synthetic context). Recommendations are the working assumption until the votes close; the outcomes go under SH-Q-007 to SH-Q-013 in [the decisions page](Wiki/motionvitals-decision.md).
- **Jacqueline's Questions SH-Q-015 to SH-Q-019** on the 5xSTS protocol, camera view and tolerances, retention, and the clinical measurement table are in her two design pages.
- **Workstreams and owners** are in [the plan](Wiki/plan.md) and issues #19 to #26. Briefs C1, D1, D2, E1, and F1 need no laptop and no clinicians and can be run as parallel agent tasks tonight.
- **Branches:** `kate/protocols` is two commits ahead of `main` and touches `Wiki/index.md`, `log.md`, and `plan.md`, which have moved since; expect a merge to resolve. No pull requests are open.
- **Identifiers:** the plan's "how to pick up work" section lists the next free task, question, and source numbers. Check it before adding one; parallel pull requests have collided on numbers three times already.

## For a coding agent starting now

1. Read `AGENTS.md`, `Wiki/AGENTS.md`, `Wiki/plan.md`, and the one brief you were given. Run `uv sync --locked --extra vision --extra dashboard` and `just test-vision` to see the baseline pass.
2. Work on a branch named `<initials>/<topic>`. Stay inside the brief's files and acceptance checks. Add tests beside the code.
3. Never commit `artifacts/`, `data/`, recordings, model weights, personal names beyond the role labels already in use, Windows account names, or Tailscale credentials.
4. When a change touches project knowledge, update the owning Wiki page and add a dated entry at the top of `Wiki/log.md` in the same pull request. Do not start a second task list.
5. Open a pull request against `main` linking the task identifier, and stop at the brief's acceptance checks rather than widening scope.
