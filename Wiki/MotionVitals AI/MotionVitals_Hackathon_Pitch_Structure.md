# MotionVitals AI — Hackathon Pitch Structure & Content

**Working title:** MotionVitals AI / FunctionIQ / FunctionLens (replace after team vote)  
**Purpose:** 2026 ExecuTorch Hackathon submission — **not** a VC fundraising pitch  
**Format:** One recorded **4–5-minute, 16:9 video** combining slides, engineering evidence, and an authentic application demo.  
**Deadline:** Submit the event-platform project, video and linked repository by the organizer's **1:00 PM deadline**. Confirm timezone in the event portal.  
**Document status:** Presentation outline and draft messaging; technical claims must be verified by the engineers before recording.

---

## 1. Presentation goal

**Core story:** Weight-loss therapies are changing millions of bodies. We're developing an on-device AI platform to measure how those bodies **function**.

**Hackathon-first priorities:**

1. Establish a timely, clinically credible problem without turning this into a business pitch.
2. Show that this is a **platform for multiple functional assessments**, not just a chair-stand counter.
3. Demonstrate what actually runs on the team's hardware and through **ExecuTorch**.
4. Make model compatibility, measured performance, implementation choices and limitations easy for judges to understand.
5. Show **one excellent, authentic assessment demo** and finish with a compelling platform vision.

We do **not** need to disclose proprietary future scoring concepts, confidential commercialization strategy, financial forecasts, or private technical know-how. We **do** need to be accurate about the implementation and provide enough reproducibility to substantiate technical claims.

## 2. Recommended presentation format

- Create **one cohesive recorded presentation**, not a deck and a separate unrelated video.
- Use approximately **seven slides/screens** plus the actual demonstration (an additional model-results slide is fine if necessary).
- Keep medical/business context to **about 75 seconds**.
- Reserve **~105 seconds for the demo**, with **~40 seconds for measured technical results**.
- Use a mix of motion-led cinematic slides, real product capture and engineering data.
- Video length target **4:30**; leave headroom below five minutes.
- Ensure the final video is successfully uploaded and playable. The repository should contain evidence, instructions, model information, measured results and limitations.

### Proposed running order

| Sequence | Timestamp | Content | Lead | Purpose |
|---|---|---|---|---|
| 1 | 0:00–0:35 | The biology: weight loss, fat mass, lean mass and functional uncertainty | Kate | Clinically grounded hook |
| 2 | 0:35–0:55 | Market scale and emerging measurement opportunity | Kate | Importance and relevance |
| 3 | 0:55–1:15 | Functional assessment library: chair stands, gait, balance, SPPB | Kate | Explain the platform use cases |
| 4 | 1:15–1:40 | Workflow and on-device architecture | Cam / Dave (confirm) | Bridge clinical need and implementation |
| 5 | 1:40–2:20 | Snapdragon / ExecuTorch models, backends and verified experiments | Dave / Jack (confirm) | Hackathon technical evidence |
| 6 | 2:20–4:05 | Real demo, pose output, assessment and result | Engineering team | Show functionality |
| 7 | 4:05–4:30 | Multiple markets, next steps, team, closing | Kate / team | Finish with the platform vision |

**Presenters and assignments are provisional**; confirm with the team before recording.

---

## 3. Slide-by-slide content

### SLIDE 1 — The biology

**Headline:** **Weight Loss Changes More Than Fat**

**Five-second visual idea:** A premium biomedical body-composition illustration with a subtle visual flow from weight-loss treatment to body composition to physical function. Dark midnight navy background; luminous teal data accents. Avoid visualizing GLP-1 medications as directly destroying muscle.

**On-slide copy (minimal):**

> Modern metabolic therapies produce substantial weight reduction.  
> **But body composition and physical function are not the same outcome.**
>
> **~75% fat mass / ~25% lean mass**  
> *Composition of weight lost in the tirzepatide SURMOUNT-1 DXA substudy; not equivalent to skeletal-muscle or strength loss.*

**Suggested narration (~35 seconds):**

> “Modern metabolic treatments can produce remarkable weight loss. But that loss changes more than body fat. In a tirzepatide body-composition substudy, roughly a quarter of the weight lost was lean mass. Importantly, lean mass isn't the same thing as muscle strength or mobility. That raises a question: as patients change physically, how do we measure whether they maintain the ability to stand, walk and function?”

**Scientific precision:** GLP-1–based therapies do **not** literally “eat muscle.” Changes in lean mass can include non-muscle tissues and water; they do not automatically prove muscle weakness. Do not claim medication-induced functional decline without supporting evidence.

**Source:** Look et al., *Body composition changes during weight reduction with tirzepatide in SURMOUNT-1* (2025): https://pmc.ncbi.nlm.nih.gov/articles/PMC11965027/

### SLIDE 2 — Why this matters now

**Headline:** **A $66 Billion Treatment Market. A New Measurement Challenge.**

**Five-second visual idea:** Oversized, beautifully typeset financial/adoption numbers with restrained, fine-print source labels. This is **context**, not our serviceable market estimate.

**On-slide copy:**

- **$66B** — reported worldwide obesity-medication sales in 2025, **at list prices** (IQVIA estimate).
- **11%** — U.S. adults reporting current GLP-1 use for weight loss (Gallup, 2026).
- **THE GAP:** scalable, objective physical-function measurement alongside weight and body-composition tracking.

**Suggested narration (~20 seconds):**

> “This is already a major therapeutic market, with tens of billions in obesity-drug sales and widespread patient use. But weight and laboratory markers don't capture the full story. We see an opportunity to make repeatable physical-function measurement a practical part of clinical research and, ultimately, patient care.”

**Guardrail:** $66B is the **medication market**, not the addressable software market; do not imply all GLP-1 users need monitoring or that monitoring is reimbursed.

**Source starting points:** IQVIA 2025 review: https://www.iqvia.com/blogs/2026/03/iqvia-early-bird-2025-revealed ; Gallup GLP-1 use: https://news.gallup.com/poll/712157/glp-usage-reaches-new-high.aspx

### SLIDE 3 — Clinical assessment library

**Headline:** **One Platform. A Battery of Functional Assessments.**

**Visual direction:** Four large cinematic tiles with simple human poses / silhouettes. Make this **clean and image-first**; do not cram descriptions or formulas onto the slide.

| Tile | Assessment | Measures |
|---|---|---|
| 1 | **Chair stands** | **30-second chair stand:** repetitions in 30 s; **five-times sit-to-stand:** completion time |
| 2 | **Gait speed** | Time and walking speed over a standardized, calibrated distance |
| 3 | **Standing balance** | Maintaining defined stance positions under a standardized protocol |
| 4 | **Short Physical Performance Battery (SPPB)** | Composite battery combining standing balance, gait speed and **five** chair stands; established 0–12 composite score |

**Suggested narration (~20 seconds):**

> “We're not developing an exercise counter. We're building an engine that can host a library of standardized physical-performance assessments: chair stands, walking speed, balance and the Short Physical Performance Battery. Different tests answer different clinical questions, and each one needs its own scoring rules.”

**Implementation label:** Each module should be tagged **demonstrated**, **in development**, or **planned** based on actual code and tests. Do not present the full module library as already validated.

**Source for SPPB test definition:** National Institute on Aging and NIH materials; validate exact test protocol and source document in the published reference list.

### SLIDE 4 — Platform workflow / architecture

**Headline:** **From Movement to Functional Data**

**Visual direction:** Horizontal four- or five-step pipeline, over a minimal silhouette / pose-estimation animation; embed or transition to a real UI screenshot if available.

> **Camera capture → On-device pose estimation → Assessment-specific scoring → Quality review → Structured results**

**Secondary line:** **One AI engine. Multiple assessment protocols.**

**Suggested narration (~25 seconds):**

> “The approach is modular. We capture a standardized movement, estimate body landmarks locally, apply the scoring rules for that assessment and generate results that can be reviewed over time. This is the point where the clinical assessment protocol meets practical on-device AI.”

**Important technical split:** Pose inference is an AI-model task; counting, timing, protocol checks, and composite scoring may be deterministic logic layered on top. Do not describe them all as learned predictions unless that is literally what the code does. Show only actual connected paths; label mock or example data.

### SLIDE 5 — Engineering achievement / technology evidence

**Headline:** **Making AI Work on Device**

**Visual direction:** Genuine architecture and benchmark results, not speculative sponsor-logo wallpaper. Show Qualcomm Snapdragon X Elite hardware, Meta ExecuTorch runtime and model/backend results only where **verified**. A clean compatibility matrix beats a long bulleted list.

**Core visual: actual model experiments**

| Model / version | Task | Device / OS | Backend | Ran? | Measured result / failure |
|---|---|---|---|---|---|
| *Team to populate* | *e.g. pose* | *actual device* | *CPU / XNNPACK / verified NPU* | *Yes/No* | *latency, error, unsupported op* |
| *Team to populate* | | | | | |
| *Team to populate* | | | | | |

**Suggested narration (~40 seconds, adapted to verified results):**

> “Our engineering challenge was getting useful computer-vision models running in a constrained local environment. We evaluated multiple models and backends, documented which combinations actually ran and which failed, and built the assessment workflow around those findings. Here are the measured results, not just a theoretical architecture.”

**To be confirmed by Dave / Jack / Boris before recording:**

- Actual model names, versions and **number tested**; team meeting mentions different counts, so do not print any until reconciled.
- What exactly runs through **ExecuTorch** as `.pte` inference, on which physical device and backend.
- Which operations run in browser MediaPipe versus ExecuTorch versus deterministic code.
- Whether inference ran on a **Snapdragon X Elite laptop**, versus export/tests conducted on Linux elsewhere.
- Whether **Qualcomm NPU delegation** was genuinely observed; no NPU badge without proof.
- Number of successful/failed conversions or deployments and what failure categories taught the team.
- Latency, resolution, model sample counts and limitations where measured.

**Engineering note:** Do not include QNX or additional Qualcomm technologies merely because they are relevant to the sponsor; list **only tools actually used**.

### SCREEN 6 — Demonstration (not a static slide)

**Headline for optional transition card:** **Now, Watch Function Become Data.**

**Target duration:** **~105 seconds**

**Suggested on-screen sequence:**

1. Show the physical device, camera setup and working application.
2. Show **one genuine standardized movement test** performed by a team member; make capture conditions and protocol visible.
3. Show real body-landmark or pose output **from the actual implemented pipeline**.
4. Show actual repetition counting / timing / other calculated fields and associated output.
5. Open the assessment result, visible quality flags and any structured record that truly exists.
6. Tie that one working demonstration to the wider assessment-engine architecture, without pretending every module has been completed.

**What to say:** Have the engineer narrate exactly what is happening in the running system, which runtime performed inference, where scoring executes and which values are measured rather than illustrative.

**Recording choice:** A prerecorded capture of a real working demo is acceptable and often safer than relying on a live improvised run. Clearly identify any **synthetic** visualizations, scripted examples or illustrative analytics. Never present simulated values as observed patient data.

**Judge takeaway:** “This is a real, reproducible technical prototype with a clinically motivated use case.”

### SLIDE 7 — Expansion, team and memorable close

**Headline:** **One AI Engine. Many Clinical Applications.**

**Visual direction:** One centered platform engine branching to six beautifully designed categories—metabolic health, clinical trials, geriatrics, oncology, neurology, rehabilitation. Team photo along bottom, if available. One or two lines maximum.

**On-slide message:**

> **First focus:** metabolic health and research  
> **Broader potential:** geriatrics • oncology • neurology • rehabilitation • clinical trials
>
> **Built by a multidisciplinary clinical + AI + systems + product team.**

**Team names / roles** (confirm spelling and assignments with the group):

- **Kate** — clinical strategy, medical science and product positioning
- **Dave / David** — systems engineering and architecture
- **Boris** — AI, computer vision and inference
- **Cam** — product storytelling, marketing / user experience
- **Jack / Jacqueline** — model testing / engineering contributions (confirm exact role and whether listed separately)

**Suggested close (~25 seconds):**

> “Today we've demonstrated the foundation of a platform that turns movement into measurable functional data. We started with a challenge emerging in metabolic health, but physical function matters in virtually every area of medicine. One engine, multiple clinical assessments—and a clearer picture of what people can actually do.”

**Optional closing visual:** Team photo, project brand, GitHub repository URL, and the platform tagline **“Beyond weight. Measure function.”**

---

## 4. Visual production brief for Gamma

Paste the following into Gamma's styling instructions:

> Design a sophisticated 16:9 healthcare-AI hackathon presentation: **Apple product keynote meets a serious engineering demonstration**. Midnight navy backgrounds, luminous teal and mint, subtle electric-violet accents, editorial-size typography, dramatic negative space and carefully composed scientific movement visuals. A consistent motif is **human movement turning into digital pose landmarks and structured functional measurements**. Prioritize image-first, high-contrast slides with one idea understood in five seconds. Do not create a conventional corporate pitch deck, busy bullet lists, fake app screenshots, fake metrics or misleading medical illustrations. Slides 1–3 should be cinematic and accessible, slide 4 should use a clean architecture flow, slide 5 should look like a credible engineering benchmark, and the ending should feature the real team and a minimal expansion map. Maintain scientific precision: lean-mass change ≠ measured muscle-function decline. Use actual images, technical records and screenshots from the team's build wherever possible. Do not invent technology use, model success, NPU performance or verified clinical claims.

### Suggested transitions

- **Slide 1 → Slide 2:** Biological question → enormous real-world treatment adoption.
- **Slide 2 → Slide 3:** Population and unmet measurement need → standardized assessment library.
- **Slide 3 → Slide 4:** Clinical test types → reusable software engine.
- **Slide 4 → Slide 5:** Platform logic → specific on-device engineering challenge.
- **Slide 5 → Demo:** “And here is what actually runs.”
- **Demo → Slide 7:** One functional test today → scalable assessment family tomorrow.

---

## 5. Recording, submission and verification checklist

- [ ] Confirm final project name / tagline and all presenters.
- [ ] Confirm **every technology logo** reflects actual work.
- [ ] Confirm exact **model count**, success/failure taxonomy and backend evidence.
- [ ] Confirm runtime claims (ExecuTorch `.pte` / CPU / NPU / OS / device).
- [ ] Confirm which assessment modules are **working**, **partial**, **demo-only** or **planned**.
- [ ] Capture one coherent genuine demo showing input, inference output, scoring and results.
- [ ] Label synthetic values and illustrative footage.
- [ ] Rehearse narration and screen transitions; aim at ~4:30.
- [ ] Export video 16:9, readable on a laptop with sound.
- [ ] Verify the final GitHub README links to reproduction details and the demo.
- [ ] Fill out project name, description, technologies and team roster in the event portal.
- [ ] Upload video **before 1 PM in the event's stated timezone**, then verify saved and playable.

---

## 6. Recommended next decision

**Proceed with the clinical-breakthrough story followed by engineering proof:** approximately **75 seconds** of medical and market context, **65 seconds** of platform and measured technical results, **105 seconds** of actual demo and a **25-second close**.

This gives the judges a compelling reason the technology matters **without allowing a VC narrative to displace the hackathon's technical criteria**.

---

## 7. Scientific references to retain in notes / repository

1. **SURMOUNT-1 DXA substudy (2025)** — body composition under tirzepatide; **lean mass is not identical to muscle strength or function**: https://pmc.ncbi.nlm.nih.gov/articles/PMC11965027/
2. **IQVIA 2025 obesity-medication market discussion (March 2026)** — treatment-market context, at list prices: https://www.iqvia.com/blogs/2026/03/iqvia-early-bird-2025-revealed
3. **Gallup GLP-1 usage report (2026)** — population-adoption context: https://news.gallup.com/poll/712157/glp-usage-reaches-new-high.aspx
4. **ADA obesity pharmacotherapy care standards (2026)** — assessment of muscle strength and function, including chair-to-stand and walking tests: https://doi.org/10.2337/doci25-0008

These scientific sources support the clinical motivation, **not** the accuracy or clinical validity of this hackathon prototype.
