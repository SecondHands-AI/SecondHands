# MotionVitals AI — video storyboard

Target: **4:40**, hard editorial cap **5:00**. Five visual screens; switch away from screen 3 into actual software for most of its 100-second slot. Read PRESENTATION_SCRIPT.md as written for the evidence currently available. A live integrated run must be verified before using its optional replacement.

| Time | Screen / presenter | Picture and action | Evidence rule |
| --- | --- | --- | --- |
| 0:00–0:25 | 1 / business | Large question: “Did the patient function better?” Small paired labels: biological effect / physical function. Anamorelin evidence in footer. | No claim about rescuing a failed drug. |
| 0:25–0:55 | 1 / business | Reveal the financial-context card: ~$2.1–$3.3m modeled Phase II eNPV; 30–48% ROI. | Model for digital endpoints generally; table-based range, not MotionVitals savings. |
| 0:55–1:15 | 2 / business | Workflow: capture → local perception → protocol rules → reviewable result. Status strip distinguishes CPU export from pending integration. | “Proposed workflow”; show the actual runtime path separately. |
| 1:15–1:35 | 3 then software / engineer | Open patient example mode. Keep synthetic/example labels visible. Explain the two components being demonstrated. | No camera image from an illustration presented as a participant. |
| 1:35–2:00 | Actual interface / engineer | Run the example, show instructions and movement progression. Allow approximately 15 seconds without narration. | Sample timing remains a sample. |
| 2:00–2:25 | Clinician interface / engineer | Select a repetition, inspect sample timeline and visibility gap; demonstrate review/export if reliable in rehearsal. | Sample QC is not validated automatic QC. |
| 2:25–2:55 | Actual export/evidence / engineer | Show export source label, then the recorded YOLO ExecuTorch result and model/runtime/backend. Allow time to read. | Linux CPU result; no Snapdragon/NPU benchmark. Do not show secrets or home paths. |
| 2:55–3:50 | 4 / business | 200 patients × 4 visits = 800 assessments. Show $3,200 gross labor saving, $23,000 illustrative rollout cost, −$19,800 net. Explain buyer and validation-first pilot. | No-repeat simplified scenario; all numbers are assumptions. |
| 3:50–4:40 | 5 / business | Shared platform foundation under trials, frailty-related function, PT and a separate wellness branch. End on design-partner ask and GitHub URL. | Future modules; separate evidence and intended-use gates. |

## Visual design

16:9; deep green, warm white and mint; large readable headings; native editable text and diagrams. Product screen 3 uses an authentic repository screenshot of a synthetic clinician example. Its generated illustration is clearly labeled by the interface and caption. It is not live scoring evidence. Full-screen software should replace that slide during recording, not a scaled picture of a screen with unreadable text.

The deck's notes carry evidence limits. Keep sources visible but subordinate. Use no stock photos. Avoid sponsor logos whose role or usage permissions are uncertain; label the verified technology in words.

## Recording branches

**Current-evidence branch:** the complete script demonstrates the interface workflow plus the separately recorded ExecuTorch component. It explicitly acknowledges that target-device integration is unfinished. This is honest but weaker on technical judging.

**Integrated branch:** if the engineers demonstrate a complete run on the Snapdragon device, replace only the demo narration with the conditional paragraph in PRESENTATION_SCRIPT.md; fill device/model/backend/latency from the actual run. Preserve 100 seconds. If the demonstrated backend is MediaPipe, identify it as MediaPipe and retain the separate ExecuTorch evidence.

Do not splice a browser MediaPipe run, synthetic clinician results and an unrelated NPU profiler into a sequence that implies one pipeline.

## Timing and accessibility

The script is intentionally shorter than continuous 4:40 speech, allowing interaction and reading. Record at roughly 120–135 words per minute; use the remaining time for screen actions, not filler. Rehearse using the timestamp boundaries. If over five minutes, remove the second example interaction or shorten pauses; retain runtime and synthetic-data disclosures. Use accurate captions, high-contrast cursor highlights and a clean desktop. Keep final URL visible for at least five seconds.
