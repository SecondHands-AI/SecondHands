# MotionVitals AI — final recording checklist

Operational checklist for this presentation package. It is not a replacement for the repository's engineering task plan. Nothing below is marked complete merely because a script exists.

## Establish facts before recording

- Confirm the submission deadline/date/timezone and platform with the organizer. User reports 1 PM and a maximum ten-minute video; this package targets 4:40 and at most 5:00. Do not assume an old preparation deadline is the current submission rule.
- Choose the component-demo script or verified integrated-demo branch. Record which one is used.
- Identify actual device, OS, camera, model/version, runtime/version and backend. Current camera notes name Femto Bolt; the supplied prompt's Astra 2 is stale.
- Confirm whether the visible demo is MediaPipe in the browser, ExecuTorch on CPU, or verified QNN/NPU. They are different paths.
- Obtain a profiler/delegation record before saying NPU. Exporting a file does not prove NPU execution.
- Resolve timing endpoint with the clinical and engineering leads. Align instructions, count, finish event and export protocol ID. Current synthetic screenshots describe a draft fifth-stand protocol; other documents specify fifth-seat contact.
- Confirm what is automatic, manual, synthetic, implemented but untested, or future. The real-capture review prototype does not establish automatic clinical scoring.
- If reporting latency, record input resolution, hardware/backend, sample count, warm-up, median/p95 and whether inference or capture-to-display is timed. The 34.1 ms figure in existing notes is a Linux CPU component result.
- Test offline behavior explicitly. Browser model assets currently have external URLs. Distinguish first load, cached operation and actual no-network assessment/export.

## Prepare the screen recording

- Use the five-slide deck and script; keep real software full screen during the demo slot.
- Use only authorized participant footage. For the supplied screenshot/example, keep “synthetic” and “example” labels visible.
- Do not present the sample 14.2-second duration as observed patient data or performance validation.
- Show one review action and one source-labeled export if available; verify the file matches the displayed record.
- Show a failure/gap without implying untested automatic detection. Preserve missing data as missing.
- Label prerecorded output versus live processing of prerecorded input accurately.
- Close notifications, private chats and unrelated tabs. Hide credentials and private local paths in terminals.
- Record clear audio, cursor visibility and readable text; use 1080p or higher if available. Avoid shrinking the software into a tiny slide thumbnail.
- Rehearse the complete sequence twice with a timer. Keep screen 3/demo to 100 seconds and total to 4:40, with a five-second closing URL hold.

## Financial and scientific checks

- Say “modeled eNPV” and “digital endpoints generally.” Use the table-based Phase II range ~$2.1–$3.3m/30–48%; explain the abstract's $2.2–$3.3m/32–48% in notes if asked.
- Keep the study model, $100 sensitivity and company revenue examples separate. No double counting.
- Keep all local cost inputs labeled illustrative. No universal $100 test minimum; no observed MotionVitals savings.
- Explain the negative small-study net result. Do not hide setup, hardware, review and support.
- Describe PLOS results as another system's evidence. Do not call the prototype validated, approved, a qualified biomarker or HIPAA compliant.
- Present frailty/PT as future medical use cases needing evidence, with a separate carefully defined wellness branch.

## Final submission

- Review the entire exported video, including audio, captions, URL and runtime.
- Confirm the uploaded video plays under the permissions judges will have.
- Confirm repository and project-page links are correct; the package uses https://github.com/SecondHands-AI/SecondHands as recorded in existing project documentation.
- Inspect the submission version of the README and unresolved merge markers; the pitch package does not repair or publish the repository.
- Complete required project fields and explicitly submit. A repository push or uploaded video alone may not finish submission.
- Retain a local final video and labeled backup. Save confirmation of submission.

## Questions for the engineering presenter

1. Can you provide a current complete assessment recording and its matching exported record from the intended laptop?
2. Which model/backend produces the displayed count, and where is the evidence that the displayed clinical result came from that run?
3. Is the implemented finish event fifth stand or fifth sitting, and which clinician-approved protocol is it intended to follow?
4. What are the actual latency, failure and no-network results, with measurement definitions?
5. Which QC functions are automatic and tested, and which are manual or sample-only?

Answers may strengthen the recording, but absent answers do not authorize stronger claims. Use the supplied component-demo script as the default.
