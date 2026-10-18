# Five-times sit-to-stand: camera capture and clinician review

**Status: requested workflow with a local HTML prototype, recorded 2026-10-17.** The user requested a camera-based five-times sit-to-stand (5xSTS) assessment that records a video, captures seated and standing reference snapshots with the person's arms crossed, identifies departures from those references, and presents synchronized graphical views for a doctor. This page owns that workflow. The full measurement pipeline and clinical interpretation remain proposals; [the HTML prototype observation](#html-prototype-observation) separates implemented interface and capture behavior from simulated analysis. Clinicians still own the test protocol, acceptable variation, and interpretation under [the use-case principles](../use-cases.md#principle).

The intended result is a reviewable record of what happened during each repetition: the original video, the person's accepted reference poses, estimated movement measurements, and links from each observation back to its frames. Matching a reference establishes consistency with that pose; it does not establish a healthy posture or clinically validate the camera system. These references are personal comparison controls, not a control group or camera calibration.

## Scope and current implementation

The [movement tracker stack](tech-stack.md) owns capture, pose estimation, analysis, service, and frontend boundaries. The current [camera reader](../../src/secondhands/capture/camera.py) returns RGB images, and [dashboard processing](../../src/secondhands/api/backend.py) attaches frame identifiers and monotonic timestamps. Existing [session calibration](recognition-and-triggers.md) concerns face and hand command signals. It is not seated/standing reference capture or a validated 5xSTS assessment. The [analysis brief](implementation-briefs.md#d1--analysis-angles-rep-counter-scorers) already proposes hip height normalized between seated and standing references; this design adds reviewable snapshots and frame-linked differences to that concept. The [separate HTML prototype](#html-prototype-observation) now implements browser capture and manual review, while automatic measurement and connection to the native tracker remain unimplemented in that prototype.

[The positioning analytics page](positioning-analytics.md) owns the subsequent plan for computing the measurements this page describes: the feature set and filtering, the decision layer that weighs rules, the window classifier, and Vision-Jev, and the clinical measurement table that the clinicians confirm under SH-Q-019.

The existing [MotionVitals team specification](../MotionVitals%20AI/TEAM_PROJECT_SPEC.md) owns its supervised 5xSTS demonstration scope. The [team decision record](../motionvitals-decision.md#adopted-without-a-vote) adopts cue-to-fifth-stand timing for the demonstration; its [primary-protocol question](../motionvitals-decision.md#sh-q-008--primary-protocol-for-the-demonstration) remains open for the final team choice. This capture design follows that working convention. [SH-Q-015](#sh-q-015--which-5xsts-protocol-and-adaptations-apply) retains clinician sign-off, permitted adaptations, and how reference capture fits the protocol; those matters are not settled by the timing convention. This page does not replace the package's business scope or treat its proposed tolerances as approved clinical limits. The broader plan still lists CS-30 and SLS-01, whose tasks remain unchanged.

This workflow extends the clinical family in [the skeletal-test catalog](../requirements/skeletal-medical-tests.md). It is distinct from the 30-second chair-stand test: the proposed 5xSTS assessment measures a specified five-repetition sequence, while CS-30 counts stands within a time limit. The existing CS-30 and single-leg-stance tasks remain in [the plan](../plan.md#workstream-a--clinical-protocols).

## Clinical protocol boundary

Published instructions differ on the finishing event. The [Academy of Neurologic Physical Therapy protocol hosted by Shirley Ryan AbilityLab](https://www.sralab.org/sites/default/files/2019-12/5xsts_protocol_final.pdf) starts timing at the tester's cue and finishes at chair contact after the fifth repetition; it describes folded arms, full standing, and recording modifications. A separate [five-times sit-to-stand worksheet](https://www.sralab.org/sites/default/files/2017-06/5x-STS.pdf) ends timing at the fifth stand. These sources were reviewed on 2026-10-17; they show why the application must name and version the selected protocol rather than infer its endpoint from the test name.

Before a clinical result can be reported, the clinician-defined protocol must identify the start cue, finishing event, chair setup, arm position, permitted adaptations, practice and rest procedure, supervision, stopping rules, and handling of an incomplete attempt. Record chair height, footwear, assistive support, and relevant setup changes for later comparison. An adapted trial must remain visibly labelled as adapted. Do not attach normative cutoffs or a diagnostic score to this proposal. [SH-Q-015](#sh-q-015--which-5xsts-protocol-and-adaptations-apply) owns the remaining clinical sign-off and adaptation decisions.

The user's crossed-arm request is the intended reference posture for this workflow. The existing [live browser prototype](../../docs/live.html) and [Companion prototype](../../docs/companion.html) instruct hands on the lap; those screens are not evidence that the requested 5xSTS instructions or arm-position detection are implemented.

The clinician also determines whether the person can safely attempt the test and the extra reference captures. The patient interface provides a clear stop control and follows the approved supervision and symptom instructions. A pause or stop during the timed attempt preserves elapsed time and the interruption; it does not silently stop the clock and resume a supposedly uninterrupted standard trial.

## Capture sequence

| Stage | What the camera system retrieves | What must be checked |
| --- | --- | --- |
| Prepare | A local preview, selected camera and protocol, session identifier, and recording-consent record | One intended participant; chair, head, torso, arms, hips, knees, and feet visible through both poses; adequate lighting; a fixed camera and unchanged zoom |
| Capture seated reference | One selected seated snapshot with arms crossed, plus pose landmarks and their confidence values | An operator or clinician confirms the intended seated state and arm position; the image is clear enough to inspect |
| Capture standing reference | One selected standing snapshot with arms crossed, plus the same landmark information | An operator or clinician confirms the standing state required by the protocol; the person stays safely within the frame |
| Return to ready | The person seated in the required starting position, with references accepted and recording ready | Any practice, recovery time, and seating adjustment follow the selected protocol; reference collection is outside the timed trial |
| Record the attempt | A continuous local video, frame timestamps, estimated landmarks, and the recorded start-cue marker | Visible recording indicator; all five repetitions retained, including uncertain frames and interruptions |
| Finish and review | Finish marker, candidate repetition boundaries, quality information, and reference-difference events | The selected finishing event was observed; ambiguous events go to clinician review; stopped or incomplete attempts remain identifiable |

Capture a short stable window around each reference snapshot so the engineering analysis can estimate landmark jitter and choose a representative frame. The clinician-approved image remains the visible control; the window supplies measurement variability, not a prescribed medical tolerance. Its duration is an experiment setting until [SH-Q-016](#sh-q-016--which-camera-view-and-tolerances-are-supported) is resolved. Persist any additional reference frames only within the consented recording policy.

Each reference has a unique identifier, pose label, source frame and time, camera/setup version, model version, visible landmarks, measured features, and acceptance record. Reject blurred or incomplete captures and references whose seated and standing measurements cannot be reliably distinguished. If the person cannot adopt the required pose, record that outcome or an explicitly approved adaptation; do not make the pose acceptable simply by saving it as the reference.

Keep these references fixed for the attempt. Moving the camera or chair, changing orientation or zoom, switching the tracked person, or changing the protocol invalidates the comparison and calls for a new capture. A later visit gets its own references. Comparing visits requires compatible protocols and documented setups; an old photograph must not become an automatic calibration for a new camera position.

## From camera frames to observations

```mermaid
flowchart LR
    A[Camera frames and capture times] --> B[Consented local video]
    A --> C[Pose landmarks and visibility]
    C --> D[Phase and repetition estimates]
    R[Accepted seated and standing references] --> E[Phase-specific comparisons]
    D --> E
    B --> F[Synchronized clinician review]
    E --> F
    F --> G[Reviewed report and annotations]
```

### Keep the video and measurements aligned

One capture owner supplies both the recorder and pose estimator. Preserve the original image orientation and coordinate transform used by the model so overlays align with the stored video. Every measurement refers to a `session_id`, `camera_id`, `frame_id`, and capture time. Use elapsed time from a monotonic clock for durations and store the mapping to video presentation timestamps; calendar time is separate metadata. Processing completion time and browser arrival time must not determine clinical timing.

Recording and inference may run at different rates. Preserve the video timeline, record which frames received inference, and report dropped frames, processing gaps, and achieved rates. Never assume the advertised frame rate is the actual time base. If a gap spans the start or finish, withhold a precise automatic duration and retain the uncertainty for clinician review. The clock continues across tracking gaps, as required by the [demonstration timing decision](../motionvitals-decision.md#adopted-without-a-vote). Any manually reviewed time remains separately labelled and does not overwrite an invalid automatic result. Audio is unnecessary for the proposed capture: a synchronized cue marker can identify the start without recording conversation.

### Describe pose without erasing movement

Use the selected body-pose model to estimate shoulders, elbows, wrists, hips, knees, and ankles with per-landmark confidence. Preserve original image coordinates for overlays and body displacement. For posture comparison, also calculate body-relative measurements such as wrist position relative to the torso and distances normalized by a fixed scale from the accepted reference. Do not recenter or rescale every frame in a way that removes the sway or incomplete rise being measured.

Proposed features include hip height relative to the chair and feet, the hip-to-knee vertical separation described as leg drop in [the analysis brief](implementation-briefs.md#d1--analysis-angles-rep-counter-scorers), left and right knee angles, a visible trunk angle, shoulder/hip alignment, and wrist/elbow position relative to the crossed-arm reference. That brief identifies frontal knee angles as a weak primary discriminator, so use view-appropriate displacement features rather than knee angle alone. Label distances as pixels or normalized units unless independently calibrated metric depth is available. Label angles from RGB landmarks as projected 2D angles; they are not automatically anatomical joint angles. Depth, if available and verified, needs RGB alignment, timestamps, units, and invalid-depth handling before supporting 3D measurements.

### Recognize phases before comparing endpoints

Use a phase sequence of **seated → rising → standing → lowering → seated**. Confirm transitions using more than one observable feature and time continuity. Separate entry and exit thresholds, called hysteresis, can prevent noisy landmarks from repeatedly changing the state. Choose confirmation windows through validation without requiring extra pauses at the top or bottom. When a transition is confirmed, preserve its estimated onset time and uncertainty rather than counting processing delay as movement time.

Maintain separate counts for completed stands and completed sit–stand–sit cycles. A protocol ending at the fifth stand finishes at that stand; a protocol ending at the fifth return to the chair needs the fifth seated endpoint. A seated pose is only a proxy for chair contact unless the contact itself is observable and verified. An incomplete rise or a tracking gap must not silently become a completed repetition. Keep candidate events available for manual review, and do not automatically join an uncertain interval into a valid cycle.

Compare a standing endpoint with the standing reference and a seated endpoint with the seated reference. Rising and lowering naturally differ from both still images. Two reference poses do not define an ideal movement trajectory, so transition-phase observations need separate clinician-defined rules or descriptive measurements. In particular, the initial seated reference may include backrest contact that the selected protocol does not require between repetitions; endpoint comparison must use the relevant features rather than whole-image similarity.

### Record interpretable differences

| Observation | Proposed evidence | Display and interpretation limit |
| --- | --- | --- |
| Standing endpoint differs | Hip height and visible knee/trunk measurements relative to the accepted standing reference | Highlight the affected landmarks and show the signed difference; a difference alone does not prove an incomplete clinical stand |
| Seated endpoint differs | Hip position relative to the chair and visible knee geometry relative to the seated reference | Show a candidate seated-state mismatch; pose alone may not establish seat contact |
| Arms leave the crossed position | Confident wrist/elbow positions move outside the accepted torso-relative pattern | Show a possible arm-position change; hidden wrists mean unknown, and the model must not infer hand support from missing landmarks |
| Trunk or body displacement changes | Image-plane trunk angle and shoulder/hip displacement in the fixed view | Show the direction the camera actually observes; forward lean and lateral lean require appropriate views |
| Left and right movement differ | Paired visible landmark trajectories and projected angles | Describe apparent asymmetry; do not infer unequal weight bearing, force, or strength from it |
| Repetition timing changes | Rise, lowering, and total cycle duration, with any observed pauses | Compare repetitions descriptively; slower later repetitions do not by themselves establish fatigue or disease |
| Observation is unreliable | Occlusion, low confidence, multiple people, framing loss, timestamp gaps, or camera movement | Mark the interval unavailable or requiring review; do not color it as normal movement or a confirmed clinical deviation |

For each measured feature, retain the observed value, reference value, signed difference, units, applicable phase, and measurement quality. A flag additionally records its rule and threshold version, time interval, repetition, reference identifier, and representative video frame. Keep measurement-quality events separate from movement observations. Low model confidence means uncertain measurement, not a medical severity score.

Missing joints remain unavailable; do not carry an old skeleton forward as a current measurement. Keep completion status, measurement quality, and clinician review status separate. If count or endpoint timing cannot be recovered reliably, leave the successful completion time empty with a reason while retaining observed elapsed time and candidate events. A new physical attempt gets a new identifier; reprocessing produces a linked derived revision.

Tolerance bands combine measured capture variability with clinician-approved limits for the relevant feature and phase. No numeric tolerance is adopted here. Review flags are observations for the doctor to accept, dismiss, or amend; any clinical interpretation is a separate annotation. Automatic flags should not coach the patient to alter a standardized timed attempt unless the protocol specifically includes that instruction.

## Synchronized views for the doctor

Here, **multiple views** means coordinated panels over the same recording. One camera is sufficient to build this interface. It does not produce a measured side view, rear view, or complete 3D body from a single frontal image.

| Panel | What the doctor sees | Linked interaction |
| --- | --- | --- |
| Video and skeleton | Original video with optional landmark and confidence overlays, phase, and elapsed time | Play, pause, slow down, or step through frames; all panels use the same time cursor |
| Reference comparison | Seated and standing controls beside the selected endpoint, with an optional reference skeleton overlaid | Select a repetition and compare matching states; show alignment method and preserve the original images |
| Measurement charts | Hip-height trajectory, visible knee/trunk angles, and arm-position measurements with phase-specific reference bands | Selecting a point seeks the video; show unavailable intervals as gaps and distinguish any display interpolation |
| Repetition table | Five expected stands/cycles, detected boundaries, rise/lowering times, endpoint differences, and review status | Select a row to replay that repetition and inspect its reference comparisons |
| Event timeline | Movement observations and capture-quality events on separate lanes | Selecting an event opens its time interval, evidence frame, measured difference, and rule |
| Review and report | Selected protocol/version, completion status, automatic versus reviewed timing, setup, limitations, and clinician notes | Accept, dismiss, or correct events while preserving the original estimate and an edit record |

For example, a candidate arm-position change in repetition three would appear as a timeline marker. Selecting it would move the video to that moment, highlight the wrist/elbow evidence, display the accepted crossed-arm reference, and select the third repetition row. If the wrist was obscured instead, the same interaction would expose a tracking-quality event without asserting that the arm moved. This is an illustrative interaction, not an observed result.

Use text labels, line styles, and icons alongside color. Keep the patient-facing Home view focused on the approved instruction and recording/stop state; detailed plots and review decisions belong in the Clinic view described by [the frontend design](tech-stack.md#frontend).

If a second physical camera is later added, label the views by their real orientation, synchronize them to a common clock with measured offset/drift, capture references for each view, and record missing coverage. Combining views into metric 3D additionally requires verified camera calibration. A reconstructed view must be labelled as an estimate and must not be presented as recorded evidence. [SH-Q-016](#sh-q-016--which-camera-view-and-tolerances-are-supported) covers the first supported placement and evidence needed for additional views.

## Data record, retention, and integration

| Record | Proposed contents and purpose |
| --- | --- |
| Session manifest | Local pseudonymous participant identifier, protocol/version, consent scope, setup, camera/model/software versions, start and finish definitions, completion status, and retention choice |
| Reference set | Two accepted snapshots, their source frames/times and pose features, reference identifiers, variability estimates, and acceptance records |
| Recording and time map | Original local video and a frame-to-time mapping sufficient to seek from a measurement back to the evidence; capture gaps remain explicit |
| Pose and measurement sequence | Frame-linked landmarks, confidence, coordinate system, units, phase estimates, feature values, and unavailable values |
| Repetitions and events | Candidate and reviewed boundaries, durations, differences from references, quality events, and rule versions |
| Clinician review | Original estimates plus corrections, reasons, review timestamps, and reviewer role; report status distinguishes automatic from reviewed output |

This is a proposed extension of the [existing interface contract](tech-stack.md#service-and-interface-contract), which remains the owner of the shared `pose`, `rep_event`, and `session_summary` messages. Implementation should extend that contract with reference linkage, quality, and review metadata before updating producers and consumers. Its existing `baseline` means a prior session for progress comparison; use distinct reference identifiers for the two within-session poses. Keep lightweight live messages separate from local video storage; a recording identifier and time range can connect the review interface to the evidence without embedding video in every message.

The [on-device requirements](../requirements/on-device.md) and [use-case recording rules](../use-cases.md#rules) apply. This workflow needs explicit consent for video and snapshots, a visible recording indicator, and a stated retention choice. Routine preview does not imply permission to save imagery. Clinical review consent also does not imply permission to reuse recordings for model training or share them remotely.

Keep development recordings, snapshots, calibration, and derived participant data under ignored `data/`, outside the public Wiki and Git, as required by [repository governance](../../AGENTS.md#public-repository-content). Ignoring files is not encryption or access control. A deployed implementation needs protected local storage and deletion covering video, reference images, thumbnails, derived records, and managed copies. Any export must explicitly state whether it includes imagery, derived measurements, or a reviewed report and go through an authorized sharing action. Retention duration and export defaults remain [SH-Q-017](#sh-q-017--how-long-is-recorded-evidence-kept).

## Verification before clinical use

Evaluate the proposed pipeline against clinician-labelled recordings with consent and an independently timed reference. The labels should include start/finish events, seated and standing endpoints, arm-position observations, uncertain intervals, and incomplete or adapted attempts. Agreement with the same algorithm that generated the labels is not independent validation.

Measure repetition-count agreement, start/finish timing error and uncertainty, endpoint classification errors, false and missed flags, the share of time that cannot be measured, and alignment between video and charts. Include dropped frames, camera displacement, brief occlusion, failed reference capture, partial stands, interrupted tests, and protocol changes. Assess sensitivity to camera placement, chair height, clothing, body proportions, skin tones, mobility limitations, and permitted aids. Report results by supported condition and compare against clinician-defined acceptance limits before making accuracy claims.

Two reference snapshots cannot validate accuracy across people or conditions. Test repeated captures and separate sessions, and use participants or sessions outside any tuning set to evaluate chosen tolerances. When the system cannot observe a feature reliably, omit that automatic conclusion and retain the video for manual review. This page records the method; no such validation has been performed for this workflow. The [single task plan](../plan.md) owns follow-up status.

## HTML prototype observation

On 2026-10-17, the user requested GPT Image 2.5 concepts for the patient and doctor views followed by HTML versions. The [prototype entry page](../../docs/5xsts/index.html) links both responsive experiences and the original concepts. The image requests explicitly selected `gpt-image-2.5-sunburst`; [prompts](../../output/images/5xsts-views-2026-10-17/prompts.json) and adjacent receipts record the requested model, creation details, and image hashes. The generated people and all demonstration measurements are synthetic.

| View | Implemented behavior | Evidence boundary |
| --- | --- | --- |
| [Patient](../../docs/5xsts/patient.html) | Example flow, seated and standing reference steps, explicit camera permission, unchecked recording consent, real browser snapshot/video capture, visible recording state, persistent Stop and Break controls, larger text, optional read-aloud, explicit saving for local review | Example mode uses illustrations. Camera mode records without pose inference, automatic counting, or scoring; the user marks the finish. A break ends the attempt as interrupted. Saving a reference does not accept it clinically. |
| [Doctor](../../docs/5xsts/clinician.html) | Synchronized synthetic playback, chart, repetition selection and event lanes; reference acceptance; confirm/dismiss/undo; notes; JSON review export; opening and deleting the patient's locally saved capture | Sample signals are not extracted from the generated images. Local recordings show original video and snapshots with measurements unavailable. Manual observations and notes can be saved with that capture; exported reports exclude imagery. |

The [reference illustration asset](../../docs/5xsts/assets/reference-illustrations.png) shows crossed arms in both positions. The [patient concept board](../../docs/5xsts/assets/patient-concept.png) has an arms-down standing thumbnail, so that detail was not carried into the HTML. The [doctor concept board](../../docs/5xsts/assets/clinician-concept.png) supplies the visual direction; its illustrative numbers are not measurement evidence.

Run `node docs/5xsts/serve.mjs` from the repository root, then open [the local preview](http://127.0.0.1:4317/5xsts/). The pages have no build step or third-party runtime requests. Serving from localhost enables browser camera access where supported. Both roles must use the same browser profile and origin to share a locally saved capture; this is not a remote doctor portal. The [storage helper](../../docs/5xsts/storage.js) saves one capture package in IndexedDB, with explicit replacement and deletion controls. Media initially stays in tab memory and persists only after Save for local review. Saved media remains until explicitly deleted; this prototype choice does not resolve [the clinical retention question](#sh-q-017--how-long-is-recorded-evidence-kept), provide encryption, or establish production access controls.

The [browser verification record](../../output/5xsts-review/verification.json) records 25 passing checks in headless Microsoft Edge: example completion/interruption, linked review controls, missing-data handling, consent gating, snapshots and recording, track release, local review handoff, manual annotations, source-labelled export, deletion, camera denial, narrow layouts, larger text, 200% desktop zoom, persistent stop controls, and absence of JavaScript errors or third-party requests in those flows. Camera tests used browser-generated fake media in isolated browser contexts. [Patient desktop](../../output/5xsts-review/patient-reference.png), [patient phone](../../output/5xsts-review/patient-phone.png), [doctor desktop](../../output/5xsts-review/clinician-desktop.png), and [doctor phone](../../output/5xsts-review/clinician-phone.png) screenshots were inspected. Real hardware, other browser engines, pose accuracy, clinical validity, security, and deployment were not verified. The protocol, supported camera geometry/tolerances, and clinical retention decisions below remain open.

## Questions

<a id="sh-q-008--which-5xsts-protocol-and-adaptations-apply"></a>

### SH-Q-015 — Which 5xSTS protocol and adaptations apply?

**Open — clinician sign-off and adaptations. Context:** The user requested the video-and-reference workflow described in [this page's scope](#scope-and-current-implementation). The [clinical protocol boundary](#clinical-protocol-boundary) identifies published variants with different timing endpoints. The [MotionVitals decision record](../motionvitals-decision.md#adopted-without-a-vote) adopts cue-to-fifth-stand timing for the demonstration, while [SH-Q-008](../motionvitals-decision.md#sh-q-008--primary-protocol-for-the-demonstration) owns its final primary-protocol choice. This question concerns the remaining clinician-approved procedure, reference captures, and allowed adaptations for the requested workflow. [Use-case ownership](../use-cases.md#protocol-template) assigns that definition to clinicians; [the existing plan](../plan.md#workstream-a--clinical-protocols) also retains CS-30 and SLS-01 tasks.

**Options and examples:** Clinically sign off the demonstration's cue-to-fifth-stand procedure for the intended population, so the timer ends at the fifth accepted stand; if clinical use requires a five-return-to-seat procedure, give it a separate identifier/version and keep the demonstration choice with its owner; or define a separately labelled adapted assessment, such as allowing prescribed hand support while recording its use. Each choice needs its own identifier/version, start instructions, chair setup, arm-position requirements, stopping rules, and incomplete-result handling.

**Criteria and next step:** Clinicians select the intended population and published procedure, define allowed adaptations and reference acceptance, and state how the extra capture/practice/rest sequence fits that procedure. Preserve the distinction between a completed standard trial, an adapted trial, and an incomplete attempt. Record the answer here and close the linked task in [the plan](../plan.md#workstream-a--clinical-protocols).

<a id="sh-q-009--which-camera-view-and-tolerances-are-supported"></a>

### SH-Q-016 — Which camera view and tolerances are supported?

**Open — measurement evidence and clinician acceptance. Context:** The requested [reference comparisons](#record-interpretable-differences) and [review panels](#synchronized-views-for-the-doctor) need reliable visibility of both endpoints and the crossed arms. The hardware choice is already owned by [SH-Q-006](tech-stack.md#sh-q-006--which-camera-serves-the-demonstration); this question concerns its placement, observable features, and acceptable measurement error.

**Options and examples:** Begin with one frontal or oblique RGB view, displaying only the features it can support, such as visible arm position and hip-height change; use a side view, prioritizing the visible leg and sit/stand transition while marking the far arm/leg unavailable; or add verified depth or a synchronized second view, such as a frontal view for arms plus a side view for the chair transition, at the cost of calibration and setup work.

**Criteria and next step:** Use [the verification method](#verification-before-clinical-use) to compare endpoint visibility, reference repeatability, count/timing agreement, false flags, missing observations, setup effort, and device performance. Engineers characterize measurement noise; clinicians set acceptable feature tolerances and agreement targets. Record the supported setup and unavailable measurements here, then close the linked task in [the plan](../plan.md#workstream-g--data-validation-and-benchmarks).

<a id="sh-q-010--how-long-is-recorded-evidence-kept"></a>

### SH-Q-017 — How long is recorded evidence kept?

**Open — product and clinical workflow decision. Context:** The user requested video and two reference snapshots for a doctor's review. [The existing recording rules](../use-cases.md#rules) require explicit consent, while [the proposed data record](#data-record-retention-and-integration) must support review and correction. The request does not set a retention period, authorize remote transfer, or authorize reuse for training.

**Options and examples:** Keep evidence for the current local review and delete imagery when that review closes, retaining only the agreed summary; or retain a protected local review package for an explicitly chosen period, allowing a doctor to revisit a flagged repetition later. The first minimizes retained imagery but prevents later visual reassessment; the second supports follow-up review and requires storage, access, and deletion controls. In either case, any export is separately selected and authorized.

**Criteria and next step:** Product and clinical owners choose the review window, consent wording, report-versus-imagery export defaults, deletion scope, and the applicable retention obligations before deployment. Record the decision here and close the linked task in [the plan](../plan.md#workstream-e--service-and-storage).
