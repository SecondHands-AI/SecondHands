# MotionVitals AI — complete narration

**Target runtime: 4:40.** This version is ready to rehearse against the currently documented component evidence; it does not invent a live integrated assessment. Stage directions are not spoken. Leave pauses for the screen actions. The two-presenter version uses the speaker assignments below. The one-presenter version is the exact same complete spoken text, with every block read by the primary presenter; no verbal handoff or pronoun substitution is needed.

## 0:00–0:25 · Business presenter · Screen 1

“A treatment can increase lean body mass without demonstrating that patients are stronger. In the pivotal anamorelin studies, lean body mass improved, but handgrip strength did not. That distinction matters: a biological effect and a meaningful functional benefit are different questions. Drug developers need evidence of both.”

## 0:25–0:55 · Business presenter · Screen 1

“Collecting functional evidence repeatedly means coordinating instructions, timing, documentation and quality review across sites. There is a financial reason to improve that process. A published model estimated roughly two to three million dollars in additional expected value per Phase Two indication using digital endpoints. Those are modeled industry benefits, not savings demonstrated by MotionVitals.”

## 0:55–1:15 · Business presenter · Screen 2

“MotionVitals is the clinical application of our SecondHands movement platform. We are building toward a simple workflow: capture a standardized movement, process it locally, apply explicit scoring rules, and give the reviewer a structured result. Our initial use case is five-times sit-to-stand.”

## 1:15–1:35 · Engineering presenter · Screen 3, then patient interface

“Here are the components we can show today: the assessment interface and the separately tested ExecuTorch pose model. This interface is in example mode. The movement, timings and review flags are synthetic, so you can see the workflow without mistaking it for a validated clinical result.”

## 1:35–2:00 · Engineering presenter · Example progression

“The participant gets instructions and a clear sequence. The intended assessment captures repeated movement under a defined protocol. The exact start and finish events matter: a fifth stand and a fifth return to sitting are different measurements.”

[Let the example advance. Do not direct a participant to perform unsupervised testing. Preserve approximately 7–10 seconds for interaction.]

## 2:00–2:25 · Engineering presenter · Clinician review

“The reviewer can examine individual repetitions and the sample timeline. A visibility gap should remain visible; missing data should never become a confident measurement. The real-capture workflow supports local review, but its automatic clinical scoring is not established by this interface demonstration.”

[Select one repetition and one sample observation; show the synthetic label.]

## 2:25–2:55 · Engineering presenter · Export and runtime evidence

“Separately, our recorded engineering test exported YOLO pose estimation through ExecuTorch and compared its output with PyTorch. That run used the XNNPACK CPU backend on Linux. It is not a Snapdragon performance claim. Completing and benchmarking the connected pipeline on the Qualcomm device is the next technical gate.”

[Show the experiment record, not a synthetic NPU badge. If demonstrating an export, keep its synthetic/source label visible.]

## 2:55–3:50 · Business presenter · Screen 4

“Our first customer is a sponsor or CRO purchasing a study-level assessment service. The pilot must prove measurement agreement, usable data and workflow value.

Consider two hundred patients with four visits: eight hundred assessments. If automation saves four staff minutes at sixty dollars an hour, that is thirty-two hundred dollars in gross labor savings. A twenty-three-thousand-dollar deployment would not pay for itself on labor alone.

That tells us where to focus: reuse equipment, spread deployment costs across more assessments, and measure whether review and documentation actually improve. We should earn the business case, not assume it from a hundred-dollar test price.”

## 3:50–4:40 · Business presenter · Screen 5

“The larger opportunity is the platform beneath each assessment: capture, local inference, protocol rules, quality review and longitudinal records.

Our path starts in clinical research, then extends into frailty-related functional assessment and physical therapy. Carefully defined wellness tools could reuse parts of the same foundation. Each new use still needs its own evidence and appropriate claims.

ExecuTorch gives us a deployment route for the model; Snapdragon is our target for local execution. We are designing a privacy-preserving architecture to support healthcare data protection requirements.

We are looking for a design partner to validate one useful assessment, then build outward. MotionVitals: make physical function easier to measure, review and follow.”

[Hold the GitHub URL and pilot ask for the final five seconds.]

## One-person recording version

Read all nine blocks above verbatim, in order, as the physician/business presenter. Keep the same screen changes and pause directions. The script has no “over to my colleague” transitions, so it is a complete single-speaker script without rewriting. Operate the example using a rehearsed screen recording if live operation would disrupt narration; identify prerecorded footage clearly.

## Two-person recording version

Business presenter reads 0:00–1:15, then 2:55–4:40. Engineering presenter reads every word from 1:15–2:55. Cut at the two screen transitions, without extra introductions. The complete narration above is shared by both versions; no passages are omitted.

## Conditional integrated-demo replacement — use only after verification

Replace the 1:15–2:55 narration only if a complete recorded run proves the actual runtime and scoring path. The text below is deliberately a fill-in template, not a claim-ready script:

“This is [live camera input / prerecorded input with live inference] on [actual device]. The pose model is [model/version], running through [runtime] with [backend]. We selected [exact protocol ID]. The timer begins at [event] and stops at [event]. Watch the count and timing as the participant completes the assessment.

Here is the resulting record. It contains [actually implemented fields]. This quality indicator means [tested meaning]. The reference comparison on [number] attempts found [actual result], including [failures]. This is engineering evaluation, not clinical validation.

We measured [median and p95] model-inference latency at [resolution], using [sample count and warm-up]. End-to-end delay was [measured value, or say it was not measured]. [Describe verified offline behavior.] The actual backend is visible here, and the repository contains the reproduction steps.”

Do not leave brackets in a recording. Omit unmeasured metrics rather than estimating them. Do not claim NPU use without a delegation/profile record. Do not describe manual flags as automatically detected. Keep new narration within the same 100-second slot.
