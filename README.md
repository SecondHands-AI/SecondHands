<p align="center"><img src="docs/brand/motionvitals-logo.png" alt="MotionVitals AI" width="460"></p>

**MotionVitals AI** turns a chair, a camera and a Snapdragon device into a consistent, private measurement of trusted clinical mobility tests. A pose model and a movement-phase model run on the Qualcomm Hexagon NPU through ExecuTorch; a rules engine turns body points into repetitions, timings and quality flags; nothing leaves the device and no video is stored.

A product of **SecondHands**, built for the ExecuTorch Hackathon, Compute Track. A research prototype, not a medical device.

## At a glance

| | |
| --- | --- |
| Tests | Five-times sit-to-stand, 30-second chair stand, two-minute step test, side-by-side stance, forward knee lift, side leg lift, four-metre gait speed, timed up and go |
| On-device models | RTMPose-s (body points) and a phase classifier, as ExecuTorch `.pte` files on the Hexagon NPU; YOLO11n-pose and XNNPACK as the CPU path |
| Measured on the Snapdragon X Elite laptop | Pose 1.6 ms per frame live on the NPU, about 55 times faster than the CPU path |
| Interface | Home view for the person (one instruction, demo figures, hands-free start and stop) and Clinic view for the clinician; a data dashboard with live metrics, automated analysis and logs at `/ops` |

## Documentation

The published site in [`docs/`](docs/index.html) holds the overview video, a browser replay of the app, the pitch deck and these pages:

- [Help](docs/help.html): how to run each test, camera placement, hands-free start and stop, the data-collection day, troubleshooting and privacy. For testers and clinicians.
- [Code reference](docs/reference.html): repository map, `just` recipes, every `SECONDHANDS_*` setting, the service architecture, the WebSocket and REST interfaces, the analysis engine, models, data formats, the UI, tests, CI and deployment. For developers.
- [Technology](docs/technology.html), [healthcare case](docs/healthcare.html) and [benchmarks](docs/benchmarks.html).
- [About](docs/about.html): the team by role, the hackathon, status and the licences of key components.

## Quick start

Requires [uv](https://docs.astral.sh/uv/), [bun](https://bun.sh/) and [just](https://just.systems/).

```sh
just setup-dashboard   # Python environment with the vision, dashboard and pose extras
just setup-ui          # interface packages
just dev-api           # the service on 127.0.0.1:8765
just dev-ui            # the interface on 127.0.0.1:5173; open /tracker, or /ops for the data dashboard
just test-dashboard    # Python tests, interface tests and the production build
```

The pose model, the NPU runtime and the environment settings are described in the [code reference](docs/reference.html). Every pull request runs lint, the Python tests and the interface tests and build in CI.

## Repository

- `src/secondhands/`: the Python service (capture, perception, analysis, API, storage). The package keeps the project's original code name.
- `ui/`: the React and TypeScript interface.
- `experiments/`: model export (ExecuTorch, QNN) and benchmarks.
- `tests/`: the Python test suite.
- `docs/`: the published site.
- `Wiki/`: protocols, decisions, plan and sources. The project's earlier assistive-control proposal is kept in [Wiki/previous-proposal-assistive-control.md](Wiki/previous-proposal-assistive-control.md).
