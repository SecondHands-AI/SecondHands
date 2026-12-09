<p align="center"><img src="docs/brand/motionvitals-logo.png" alt="MotionVitals AI" width="460"></p>

<h3 align="center">Beyond Weight. Measure What Matters.</h3>

<p align="center"><b><a href="https://secondhands-ai.github.io/SecondHands/">Project site: secondhands-ai.github.io/SecondHands</a></b><br>Video, live test recordings, pitch deck, the app in your browser, and the technical documentation.</p>

**MotionVitals AI** uses a camera to turn standardized physical-performance tests into measured results. A person stands up from a chair, walks a marked course or holds a balance position. The system tracks their body landmarks and applies each assessment's own scoring rules.

MotionVitals AI is built on **SecondHands AI** for the ExecuTorch Hackathon. It is a working research prototype, not a medical device. It has not been analytically or clinically validated.

## Contents

- [The problem](#the-problem)
- [Why now](#why-now)
- [Treatment-market context](#treatment-market-context)
- [Assessments](#assessments)
- [Demonstration](#demonstration)
- [Platform](#platform)
- [Engineering evidence](#engineering-evidence)
- [Customers](#customers)
- [Future applications](#future-applications)
- [Team](#team)
- [Status and limitations](#status-and-limitations)
- [Documentation](#documentation)
- [Quick start](#quick-start)
- [Repository](#repository)
- [Sources](#sources)

## The problem

Obesity medicines can produce remarkable weight loss. These therapies reduce appetite and food intake. When the body uses more energy than it receives, both fat mass and lean tissue can change. [1, 2]

Lean tissue includes muscle, water and other tissues. A change in lean mass is not a direct measurement of muscle, strength or physical function. Age, baseline reserve, nutrition, physical activity and resistance training all affect the outcome, and other weight-loss interventions can also change lean mass. [1, 2]

The open question is what weight loss means for each person's everyday function: whether they can still rise from a chair, walk and keep their balance. Function can remain stable or improve. It has to be measured.

## Why now

Lean mass, strength and physical function are different outcomes. Physicians and researchers need to measure what happens to each of them for each person.

- **Research:** Companies are studying muscle-preservation therapies. One example is Regeneron's COURAGE study, a Phase 2 trial whose results are company-reported and investigational. [4]
- **Clinical guidance:** The American Diabetes Association's 2026 obesity standards say clinicians should *consider* regularly assessing muscle strength and function. Their examples include chair-to-stand and walking tests. This is a recommendation to consider assessment, not a mandate, and it is not an endorsement of MotionVitals. [3]

## Treatment-market context

Global obesity-medicine sales reached **nearly $66 billion in 2025**, at list prices (IQVIA, March 2026). [5]

This figure describes the treatment market. It is **not** the MotionVitals software market. The software opportunity depends on the eligible trials and the contracted patient populations that MotionVitals can serve.

## Assessments

One platform hosts multiple functional assessments. The team reports that each of the following works in the prototype:

| Assessment | What it measures |
| --- | --- |
| 30-second chair stand | Repetitions completed in 30 seconds |
| Five-times sit-to-stand | Time taken for five rises from a chair |
| Four-meter gait speed | Time and walking speed over a marked four-meter course |
| One-leg balance | How long a one-leg stance is held |
| Side-to-side balance | Balance hold in the app's side-to-side task |
| Short Physical Performance Battery (SPPB) | Standing balance, gait speed and five chair stands combined |

Notes on the assessments:

- The SPPB uses side-by-side, semi-tandem and tandem standing balance, gait speed and five chair stands. [6] A full SPPB score is shown only when all of its components and scoring are present.
- One-leg balance and the 30-second chair stand are separate assessments, not SPPB components.
- "Side-to-side" is the name of a task in the app. It is not the same as the SPPB "side-by-side" stance.
- The assessments are standardized clinical protocols, and MotionVitals is an automated implementation of them. Validating a protocol does not validate this software.

## Demonstration

The central demonstration is the five-times sit-to-stand test running in the application:

1. A participant selects the test on the device.
2. The camera captures the movement, and the system tracks body landmarks in real time.
3. The assessment times the five rises and produces a measured result.

The demonstration uses real recordings and real results. If footage is cut, it is labeled "Edited excerpt"; it is never sped up while a playback timer is presented as real elapsed time. The project never shows illustrative scores, manufactured landmarks or invented app screens as observed data.

## Platform

```text
Capture → Analyze → Score → Review → Track
```

- **Capture:** A camera records a standardized movement.
- **Analyze:** A computer-vision pose model tracks body landmarks.
- **Score:** Each assessment applies its own protocol-specific scoring rules. Pose estimation is an AI-model task; counting, timing and protocol checks are rules applied on top of it.
- **Review:** A clinician reviews the results.
- **Track:** Results are compared over time.

Review and longitudinal tracking extend the platform's value; where they are not yet live they are roadmap features. The on-device approach targets local processing and responsive feedback.

## Engineering evidence

The engineering record identifies the actual model and version, the device and operating system, the runtime and backend, the measured latency with its input conditions, and compatibility findings. The measured results and their conditions are on the [benchmarks page](docs/benchmarks.html), and the system design is on the [architecture page](docs/architecture.html).

The project separates three kinds of execution:

- pose inference running in the browser through MediaPipe;
- inference running through ExecuTorch `.pte` models;
- export-only tests that convert a model without running it on the target device.

Snapdragon and ExecuTorch are described as implemented only where the record verifies it; elsewhere they are labeled as a target. The project makes no claims about NPU acceleration, model counts, offline operation or privacy compliance without matching evidence.

## Customers

MotionVitals is aimed at two initial customer groups:

- **Pharmaceutical research:** pharma, biotech and contract research organizations (CROs) running clinical studies.
- **Physician-led obesity programs:** clinical programs that monitor patients during treatment.

The proposed business models are **study licensing** and **enterprise monitoring**. The planned path is `Validate → Pilot → Contract`, starting with validation partnerships and paid pilots. These are proposed customers and business models, not signed contracts.

## Future applications

Metabolic health is the starting point. Future applications each require their own validation:

- geriatrics and sarcopenia;
- oncology and cachexia;
- neuromuscular research;
- rehabilitation.

The next milestone is a clinical validation partner.

## Team

MotionVitals AI is built by a five-person team:

- Clinical Strategy & Product
- Systems Engineering
- AI & Full-Stack Software Engineering (two members)
- Marketing & Product Communication

The [About page](docs/about.html) describes the team by role, the hackathon and the licences of key components.

## Status and limitations

- **Working prototype:** The team has confirmed that the assessments listed above run in the application.
- **Not validated:** Working-prototype status does not establish analytical or clinical validation. Results must not be used for diagnosis or treatment decisions.
- **Roadmap features:** Clinician review and longitudinal tracking are labeled roadmap features wherever they are not implemented.
- **Market figures:** The $66 billion figure is treatment-market context, not a forecast of MotionVitals revenue.

## Documentation

The published site in [`docs/`](docs/index.html) holds the overview video, the app running in the browser (your camera, MediaPipe pose, and the same Python analysis engine under Pyodide), the pitch deck and these pages:

- [Help](docs/help.html): how to run each test, camera placement, the data-collection day and troubleshooting. For testers and clinicians.
- [Code reference](docs/reference.html): repository map, `just` recipes, every `SECONDHANDS_*` setting, the service architecture, interfaces, the analysis engine, models, data formats, tests, CI and deployment. For developers.
- [Technology](docs/technology.html), [healthcare case](docs/healthcare.html) and [benchmarks](docs/benchmarks.html).
- [About](docs/about.html): the team, the hackathon, status and licences.

Project decisions, protocols, the plan and sources are in the [Wiki](Wiki/index.md). The MotionVitals pitch material is in [Wiki/MotionVitals AI/](Wiki/MotionVitals%20AI/).

## Quick start

Requires [uv](https://docs.astral.sh/uv/), [bun](https://bun.sh/) and [just](https://just.systems/).

```sh
just setup-dashboard   # Python environment with the vision, dashboard and pose extras
just setup-ui          # interface packages
just dev-api           # the service on 127.0.0.1:8765
just dev-ui            # the interface on 127.0.0.1:5173; open /tracker, or /ops for the data dashboard
just test-dashboard    # Python tests, interface tests and the production build
```

The pose model, the runtime options and the environment settings are described in the [code reference](docs/reference.html). Every pull request runs lint, the Python tests and the interface tests and build in CI.

## Repository

- `src/secondhands/`: the Python service (capture, perception, analysis, API, storage). The package keeps the project's original code name.
- `ui/`: the React and TypeScript interface.
- `experiments/`: model export (ExecuTorch, QNN) and benchmarks.
- `tests/`: the Python test suite.
- `docs/`: the published site.
- `Wiki/`: protocols, decisions, plan and sources. The project's earlier assistive-control proposal is kept in [Wiki/previous-proposal-assistive-control.md](Wiki/previous-proposal-assistive-control.md).

## Sources

These sources support the clinical motivation. They do not establish the accuracy or clinical validity of this prototype.

1. Mozaffarian et al. (2025). [Nutritional Priorities to Support GLP-1 Therapy for Obesity: Joint Advisory](https://pmc.ncbi.nlm.nih.gov/articles/PMC12125019/). Reduced intake, nutrition and resistance training during weight loss.
2. Look et al. (2025). [Body composition changes during weight reduction with tirzepatide in SURMOUNT-1](https://pubmed.ncbi.nlm.nih.gov/39996356/). Body-composition evidence; lean-mass change is not equivalent to change in strength or performance.
3. American Diabetes Association (2026). [Pharmacologic Treatment of Obesity in Adults: Standards of Care in Overweight and Obesity](https://diabetesjournals.org/docm-care/article/1/1/5/164233/Pharmacologic-Treatment-of-Obesity-in-Adults). Clinicians should consider regular assessment of muscle strength and function.
4. Regeneron (October 1, 2026). [Phase 2 COURAGE company announcement](https://newsroom.regeneron.com/news-releases/news-release-details/phase-2-courage-trial-confirms-trevogrumab-prevents-lean-mass). Investigational, company-reported muscle-preservation research.
5. IQVIA (March 2026). [2025 Revealed: The Trends Shaping Pharma's Future](https://www.iqvia.com/blogs/2026/03/iqvia-early-bird-2025-revealed). Nearly $66 billion in global obesity-market sales in 2025, at list prices.
6. Guralnik et al. (1994). [A short physical performance battery assessing lower extremity function](https://pubmed.ncbi.nlm.nih.gov/8126356/). Balance, walking and repeated chair stands make up the SPPB.

## License

All rights reserved. This repository is published for viewing only; no one may use, copy, modify or distribute it without written permission from the SecondHands team. See [LICENSE](LICENSE). Third-party components keep their own licences; the [About page](docs/about.html) lists the key ones.
