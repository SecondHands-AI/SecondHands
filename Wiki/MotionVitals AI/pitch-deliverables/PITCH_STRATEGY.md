# MotionVitals AI — pitch strategy

Prepared 18 October 2026. Evidence-based recording draft; target-device execution and the final live demo require team confirmation. This package does not change product code or resolve conflicting repository protocols.

## Recommended narrative

Biological change and physical benefit are different questions. Sponsors need dependable functional measurements, collected consistently across visits and sites. MotionVitals is the clinical application of the SecondHands movement platform: camera capture, local perception, protocol-specific scoring, quality review and structured records. Start with one supervised chair-rise assessment and earn adoption through a paid feasibility pilot. Reuse the infrastructure for frailty-related functional assessment and physical therapy, with separately evaluated wellness tools as a later branch.

The commercial proposition is a dependable measurement workflow, with lower operational burden if demonstrated. The expansion proposition is shared infrastructure with use-specific protocols, evidence and distribution. Validation does not automatically transfer between markets.

## Six decisions for the pitch

| Item | Recommendation |
| --- | --- |
| A. Narrative | From meaningful physical function, to a reviewable measurement, to a reusable platform. |
| B. Flow | Clinical hook → proposed measurement workflow → 100-second honest component/demo walkthrough → buyer economics → platform expansion and pilot ask. |
| C. Strongest business argument | Sponsors buy usable, traceable functional evidence across sites. Reducing documentation and reconciliation work can support adoption; the pilot must establish the all-in economics. |
| D. Strongest clinical example | Anamorelin improved lean body mass without demonstrating improved handgrip strength in ROMANA 1/2. This establishes why function matters, not that a camera would rescue a drug. |
| E. Opening hook | “A treatment can increase lean body mass without demonstrating that patients are stronger.” |
| F. Engineering questions | Which actual model/backend/device runs the demo? Is scoring connected to it? Which timing endpoint is implemented? What has been tested offline? What latency and failure evidence can be shown? See recording checklist. |

## Branding

Use **MotionVitals AI** in the presentation title and commercial story. Once, explain “the clinical application of SecondHands.” Keep the SecondHands name visible in authentic interface screenshots and repository references. Do not rename screenshots or imply separate products with separate evidence. The repository's older fitness/assistive-control descriptions are historical positioning and should not drive this pitch.

## What the reviewed implementation supports

| Evidence | Defensible claim | Boundary |
| --- | --- | --- |
| `SecondHands/Wiki/experiments-before-saturday.md`, YOLO export observation; `experiments/yolo_pose_executorch.py` | Recorded YOLO11n-pose export and execution using ExecuTorch 1.5.1/XNNPACK on Linux x86-64 CPU; 640×640 input; 11,694,668-byte artifact; raw maximum absolute tensor difference about 0.0033 on one sample | No clinical accuracy study or Snapdragon result. Raw forward median 34.1 ms across ten repeats is a Linux CPU observation, not end-to-end latency. Prediction-level differences existed. |
| `SecondHands/docs/live.html` | Browser MediaPipe pose and chair-stand counting implementation exists | This path is not ExecuTorch. Model assets load from remote URLs; no first-launch offline claim. New physical-camera run was not performed for this package. |
| `SecondHands/output/5xsts-review/verification.json` | Recorded checks of patient/clinician interfaces, local capture/review, synthetic example, consent and export | Fake-camera tests; no pose inference or clinical scoring tested. Real capture remains unscored. |
| `SecondHands/docs/5xsts/clinician.html` and supplied screenshot | Review interface with sample timeline and sample flags | Synthetic data and imagery; 14.2 seconds is not a patient or product performance result. |
| `SecondHands/experiments/qnn_export_pose.py` | NPU export recipe exists | Explicitly untested. No NPU acceleration claim. |
| `SecondHands/Wiki/setup/ms-09-femto-bolt-bridge.md` | Separate depth bridge has recorded hardware observations | Not proof of integrated MotionVitals inference/scoring. Current camera documentation names Femto Bolt, superseding the prompt's Astra 2. |

These are reviewed repository records, not fresh reproduction of their tests. Some high-level documents lag the specific experiment record: the YOLO export observation explicitly identifies Linux, despite broader Mac-focused summaries.

## Evidence used sparingly

Use anamorelin for the hook. Use DiMasi for the financial context, with the detailed-table correction explained in the business case. Keep the PLOS camera-validation paper, ponsegromab and regulatory precedent in speaker notes/supporting materials, rather than turning the video into a literature review. Source links and claim limits are in BUSINESS_CASE_FOR_PITCH.md.

## Platform expansion

| Stage | Buyer and initial tool | Reused platform | New work required |
| --- | --- | --- | --- |
| Clinical research first | Sponsor/CRO; supervised exploratory 5xSTS | Capture, timestamps, local inference, protocol engine, review and export | Intended-use protocol, independent validation, controlled trial workflow and study integration |
| Frailty-related function | Geriatrics/oncology service; mobility and chair-rise trends | Same measurement infrastructure | Population suitability, clinical interpretation, utility; chair-rise alone is not a frailty diagnosis |
| Physical therapy | Rehab practice/network; repeat functional assessments and progress documentation | Capture, repeat assessment, longitudinal review | Responsiveness, workflow benefit, appropriate clinical claims and integration |
| Select wellness tools | Wellness organization; non-diagnostic mobility awareness and general movement feedback | Portions of capture and movement analysis | Separate intended use, usability, safety, pricing and channel; assess regulatory scope for actual claims |

Frailty and physical therapy are not automatically less regulated. A separate low-risk general-wellness use may have a different regulatory burden; adding a “wellness” label does not remove medical intended use. Avoid promising medical fall prediction or rehabilitation treatment decisions in that branch.

## Differentiation and adoption

The hypothesis is a useful combination of local deployment, protocol-specific measurement, explicit uncertainty, review and economical reuse across sites. Automated assessment already exists; the pose model alone is not a moat. A future defensible advantage would be evidence, reliable delivery, integrations and retained customers. None is established by a hackathon prototype.

Ask for one sponsor/CRO design partner and a measurement-validation partner. Agree independent timing/count references, usable-record rate, setup/review time, site support burden and an all-in purchasing threshold before the pilot. Commercialize study licensing plus scoped deployment/assessment services after the evidence supports the offer.

## Unresolved recording facts

The fifth-stand and fifth-seat-contact conventions conflict across current materials. Neither is silently interchangeable. Present the screenshot as a draft fifth-stand example; do not call it the selected fifth-seat protocol. Before a clinical-score demo, the clinical and engineering leads must align instructions, timer, stopping event and export protocol ID. This package deliberately makes no new protocol approval.

The target-device runtime, backend, latency, actual camera and complete offline behavior remain unverified in the material reviewed. The script has a truthful component-demo version and a narrowly conditional replacement for a verified integrated run.
