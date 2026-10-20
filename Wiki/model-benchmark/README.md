# Seated-image model comparison

The user requested a comparison of the remote model catalog using the same ten public chair photographs for face, hand, knee, and leg observations. The verified catalog has 22 entries: 21 released models and one proposed, untrained MediaPipe-landmark classifier. This is an exploratory still-image comparison, separate from the clinical protocols and sustained-runtime work in [the task plan](../plan.md#workstream-g--data-validation-and-benchmarks).

## Current evidence

The catalog assessment is complete with limitations. The [HTML report](index.html) contains all **220 dispositions across 22 catalog entries and ten photographs**: **160 successful image calls, 30 unsupported combinations, 30 not-run combinations, and zero trial errors** in the retained final records. Sixteen runners completed all ten images. This does not mean all 22 entries performed inference or supported body-part localization. The `summary` in [results.json](results.json) owns the machine-readable counts.

Remote authentication and folder permissions are resolved. The catalog was verified from the remote checkout's `Wiki/references/models/device-downloads.md`, model-storage folders, and `artifacts/model-locations.txt`. The [fixed selection](selection.json) matches the source image hashes. The public inventory retains model identities, runtime evidence, source hashes, and explicit capability limits without private runtime paths. The six entries without measured image calls are:

| Entry | Final disposition and reason |
| --- | --- |
| HSEmotion EfficientNet B0 | Ten unsupported combinations. Requires an existing face crop and predicts emotion; no emotion inference was performed. |
| Laya 421M; Laya Multilingual 322M | Twenty unsupported combinations. Both checkpoints are text-only and lack image inputs. |
| Proposed MediaPipe-landmark classifier | Ten not-run combinations. No trained checkpoint exists. |
| SelfJev 4B Vision, planned FP32 | Ten not-run combinations. Its preflight estimated 23.09 GiB required against 13.72 GiB available during this run. |
| Clef Flash 9B, planned BF16 | Ten not-run combinations. Its preflight estimated 23.30 GiB required against 13.70 GiB available during this run. |

The two memory guards stopped loading; these were not observed out-of-memory crashes or measured peak-memory results. Available RAM and conservative reserves apply to this shared-device run, not every possible deployment of these models.

The device is a Snapdragon X Elite X1E80100. Native ARM64 calls used PyTorch `2.13.0+cpu`, Torchvision `0.28.0+8fb8771`, and Transformers `5.17.0`; MediaPipe `0.10.35` used a separate x64 environment under emulation. These were CPU image calls; no NPU execution or sustained frame rate was measured.

The final report was checked at desktop and phone widths: all ten images loaded, all 220 matrix cells and CSV rows were present, spatial overlays matched recorded original-image coordinates, semantic rows had no coordinate overlays, and both guard calculations and per-image workload labels were visible. Browser checks reported no console errors. [SH-T-070](../plan.md#workstream-g--data-validation-and-benchmarks) is complete for this exploratory comparison.

## Observed findings

The pose rows emitted the following qualifying observations. Fractions count images with at least one emitted observation under the rules below; they are not accuracy measurements.

| Pose model | Face proxy | Hand proxy | Knee landmark | Hip–knee–ankle leg chain | Median image-call time |
| --- | --- | --- | --- | --- | --- |
| MediaPipe Pose Full | 10/10 | 10/10 | 8/10 | 7/10 | 69.0 ms |
| PoseNet MobileNet | 10/10 | 10/10 | 4/10 | 3/10 | 219.0 ms |

These models used different runtime profiles: MediaPipe ran through x64 emulation, and PoseNet ran in native ARM64 PyTorch. The dedicated MediaPipe Face Detection row emitted faces on 6/10 images, Face Landmarker on 3/10, and Gesture Recognizer emitted qualifying hands on 4/10; their median calls were 20.3 ms, 27.7 ms, and 42.5 ms respectively. MobileNetV2, MobileNetV3 Small, and DeepLabV3 completed inference but do not expose the four separate body-part observations; their native summaries remain inspectable.

Eight semantic runners completed all ten images. SmolVLM and Vision-Jev returned or scored yes for all 40 part questions each. These include leg positives on images [015](../test%20images/seated-015.jpg) and [017](../test%20images/seated-017.jpg), whose lower legs are cropped, and image [011](../test%20images/seated-011.jpg), whose dress hides the individual legs. This visual inspection illustrates why yes-answer frequency cannot establish correctness; it is not an annotated accuracy study. Mapika FP32 emitted leg-positive answers on 7/10 images, with a median 71.8 seconds for its four-question image request. The HTML preserves every model's individual answers, scores, workload, and timings without ranking text answers as equivalent to localization.

## Fixed image selection

The image numbers are **001, 002, 007, 009, 010, 011, 015, 017, 020, and 022**. Seven are full-length views, one has leg landmarks covered by clothing, and two crop part of the lower body. The set includes crossed legs, a small subject, a hand near the face, low resolution, and monochrome photographs. Each input retains its original composition, recorded dimensions, SHA-256 checksum, source page, author, and license in [selection.json](selection.json).

The selection is fixed before examining model outputs. It is a convenience sample without demographic labels, measured heights or weights, reference joint coordinates, or clinical outcomes. A predicted joint under clothing is not automatically an error; covered and cropped landmarks need separate interpretation.

## Comparison method

The [execution harness](../../experiments/benchmark_seated_models.py) uses the following method. The current worker records establish which steps actually completed; a configured protocol does not establish successful inference.

Each model retains its checkpoint identity, runtime, input requirements, and supported outputs. A face-only model does not fail a knee-detection test: that feature is unsupported. The two pose adapters use a nose-plus-two-eyes proxy for a face and individual wrist proxies for hands. These are not dedicated face or hand detectors.

Keep spatial localization, semantic presence answers, classification, and segmentation distinct. A visual-language model's “yes” answer is a textual claim that a body part is present; it supplies neither its coordinates nor a body-part count. Preserve the raw answer and parsing failures. Class labels and masks retain their native meaning unless an explicit feature mapping establishes a supported body-part observation. Compare emitted-output fractions only within the same output type and capability, and label semantic scores as uncalibrated.

The [spatial adapters](../../experiments/seated_benchmark_vision.py) apply these observation rules. Counts aggregate all qualifying returned people or detections; the semantic prompts instead ask about the main seated person.

| Adapter | Qualifying observation |
| --- | --- |
| MediaPipe Pose Full | Detection and presence settings are 0.5. Each counted landmark must be in the original image and meet both visibility and presence thresholds of 0.5. A knee needs its own landmark; a leg needs a same-side hip, knee, and ankle that all qualify. |
| PoseNet MobileNet | Uses a 257-pixel-wide by 513-pixel-high padded RGB input with aspect ratio preserved, then maps coordinates back to the original image. Pose and decoder-root thresholds are 0.25; each counted point must be in frame with score at least 0.5. It uses the same knee and hip–knee–ankle leg-chain rule. |
| MediaPipe Face Detection / Face Landmarker | Detection threshold is 0.5; the landmarker also uses a 0.5 presence threshold. Counts are returned face boxes or landmark groups. The landmarker does not expose a per-face detection score. |
| MediaPipe Gesture Recognizer | Hand detection and presence thresholds are 0.5. A counted hand has all 21 returned points in frame. Gesture and handedness scores are not hand-detection confidence. |

The [semantic adapters](../../experiments/seated_benchmark_hf.py) ask whether the face, at least one hand, at least one knee location, and at least one leg traceable from knee toward ankle are visibly identifiable. The context excludes hidden or out-of-frame parts, while allowing clothing when the individual outline is clear. These visibility questions differ from the spatial hip–knee–ankle emission rule. The prompt families also differ: generative models answer questions, decision models score questions or a proposed yes answer, and image/text encoders compare visible-versus-hidden descriptions. The exact text is retained in the adapter source and model metadata.

A strict standalone yes/no answer is required for each SmolVLM question; InternVL must return explicit answers for the four named parts. Missing or ambiguous answers become feature errors, not negative answers. Decision scores above 0.5 mean yes, below 0.5 mean no, and exact ties are undecided. For a valid decision score `p_yes`, the displayed confidence is `max(p_yes, 1 - p_yes)` and the raw score is retained separately. Similarity scores, decision-head scores, and generated text are distinct evidence and are not calibrated correctness probabilities.

One measured image call performs the adapter's whole workload:

| Model or family | Work inside one image call |
| --- | --- |
| MediaPipe spatial tasks | One task API invocation, which may contain multiple internal stages. |
| PoseNet, MobileNetV2/V3, DeepLabV3 | One network forward followed by task-specific decoding. Image classification and person segmentation do not identify the four separate body parts. |
| SmolVLM | Four independent generation requests, one question per part, with at most eight generated tokens per answer. Image splitting is disabled and the processor's longest-edge setting is 512 pixels. |
| InternVL3 | One generation request with four questions and at most 80 generated tokens. Uses one full-image tile resized to 448 × 448, without preserving aspect ratio. |
| Vision-Jev / SelfJev | Four independent backbone forwards, one question per part. SelfJev does not use the upstream shared-prefix optimization. |
| MobileCLIP2 / SigLIP2 | Four pairs of visible-versus-hidden descriptions. MobileCLIP encodes the image once against eight text embeddings cached during loading; SigLIP re-encodes the image and eight descriptions together on each call. Paired softmax scores express relative similarity. |
| Laya Vision, Mapika, Clef Flash, JEVision | One library request containing four questions. Internal forward work depends on that runtime; one request does not establish one network forward. |

Semantic image decoding first caps the longest edge at 768 pixels while preserving aspect ratio, then each model applies its own preprocessing. MobileCLIP resizes the shortest edge and center-crops to 256 × 256, which can exclude legs or other parts near the image edges. Input sizes, token budgets, dtype, and runtime compatibility adjustments are retained in the model metadata and adapter source. Unsupported HSEmotion and text-only entries perform compatibility assessments without image inference; the proposed classifier has no checkpoint.

Each model/image pair is successful, failed, unsupported, or not run. A model-loading failure differs from a successful inference that emits no detections. A trial error can also mean generated text could not be interpreted as an answer; the text and any measured generation time are retained. Any invalid semantic feature makes the overall trial an error, while valid per-feature observations remain eligible. A successful classifier or segmentation trial can have all four requested features unsupported. Spatial overlays use original image pixels. An interrupted or resource-limited worker retains its observed trials and gives unobserved pairs explicit reasons; missing records are never invented measurements.

The saved output scope differs by model: spatial models retain returned coordinates and scores; semantic models retain answers or decision scores; classifiers retain their top five classes and tensor summaries; segmentation retains per-class pixel counts and tensor summaries. Full classification logits, segmentation pixel masks, and segmentation logits are not stored.

Each model runs in a separate process using locally cached weights. Loading is timed separately from one warm-up on the first selected image and one measured call for each of the ten images. Loading includes the loader's internal framework imports; image timers include decoding, preprocessing, inference, and postprocessing, but exclude JSON disk writes. The comparison median uses only successful overall trials and excludes loading, warm-up, and trial errors; an invalid answer can still retain its measured elapsed time in the individual record. Compatibility-only initialization is labeled adapter setup rather than model loading.

The report labels each row's per-image workload. Latencies do not represent equal computational work across models: four generation requests, one task invocation, and shared image/text scoring differ. MediaPipe uses x64 emulation with runtime-managed threads; PyTorch uses native ARM64 with four intra-op threads, a different quantity from total process threads. A still-image latency is not sustained frame rate or an NPU measurement. The shared laptop's concurrent activity can affect timing; this single pass does not establish robust speed rankings.

Large-model memory checks compare the available physical RAM during this shared-device run with checkpoint-derived resident storage, a 2 GiB host reserve, and the larger of estimated loading workspace or forward workspace. Forward workspace reserves at least 2 GiB or 20% of resident storage, whichever is larger. The selected dtype and reserve calculation are recorded per model. A guard refusal is a reasoned non-run, not an observed out-of-memory crash or inference failure; these estimates are not measured peak memory use or proof that a model could never run on a device with this total RAM. Finite synthetic operator checks do not establish full-model reduced-precision inference or throughput.

The final records retain the accepted runs after runtime and preprocessing corrections. An earlier Mapika BF16 warm-up was stopped before any measured images; the reported Mapika run used FP32. SelfJev's FP32 memory guard stopped loading, and no full-model BF16 or FP16 SelfJev inference is claimed. The separate CPU dtype diagnostic in the result provenance measures synthetic operators and informed the precision choice; its timings are not model throughput.

Detection coverage measures how often a spatial model emits an output; semantic yes-answer frequency measures how often a model answers or scores yes. Confidence summarizes model scores under the adapter's stated rule. None of these measures is localization accuracy. These photographs have no verified reference landmarks, so an accuracy percentage, precision, recall, or clinically meaningful ranking cannot be computed from emitted coordinates or text alone. The HTML comparison exposes the original images, recorded overlays, and raw answers for inspection, with the same caveat beside the summary.

## Source and publication limits

The source photographs keep their individual licenses and attribution from [the collection manifest](../test%20images/manifest.json). Generated reports must retain those credits. Model weights, credentials, personal home paths, account names, and private device data remain outside the published report. No repository commit or push is part of this run.

## Pitch slide

The [editable PowerPoint slide](pitch-slide.pptx) and [offline HTML slide](pitch-slide.html) condense this benchmark into one 16:9 slide, as requested on 2026-10-18. The [PNG preview](pitch-slide.png) shows the same layout. The slide presents the catalog scope and qualifying knee and leg-chain output counts, distinguishes joint coordinates from semantic presence answers, and retains the coverage-versus-accuracy and CPU-only limits. It does not select a production model or establish a clinical result.

Both slide formats have a **View full benchmark** button. The HTML uses a relative link to [the original report](index.html). PowerPoint targets that report's absolute file URL in the checkout where it was generated, so the link survives copying the slide into another deck on the same machine. Update the PowerPoint hyperlink when moving the deck to a different machine or sharing it online. The PNG is a visual preview and has no clickable link. Speaker notes preserve the benchmark scope, different adapter thresholds and runtime profiles, and evidence limits.

The [slide generator](../../experiments/render_benchmark_pitch.cjs) reads the retained [results](results.json) and stops if the headline figures or plotted counts change, prompting a narrative review. It does not run inference. Regenerate the HTML and PowerPoint from the repository root:

```powershell
npm install --prefix artifacts/benchmark-slide-tools pptxgenjs@4.0.1
node experiments/render_benchmark_pitch.cjs
```

Verification on 2026-10-18: Claude independently recounted both pose rows and checked the summary totals. Chromium opened the HTML offline at 1920 × 1080 and 390 × 844 without script errors or overflow; the report button opened the original HTML, and keyboard focus reached the link. The PNG was captured at 1920 × 1080 and visually inspected. HyperFrames 0.8.172 checked an unchanged copy of the static slide with zero lint, runtime, or layout findings; all 140 sampled text contrast checks passed. PowerPoint package inspection confirmed exactly one slide, editable text, speaker notes, and both button hyperlink relationships pointing to the original report. Desktop PowerPoint rendering was not tested on this machine.

## Model ranking slide

The [two-slide PowerPoint deck](benchmark-pitch-deck.pptx) contains the original summary followed by the requested all-model evidence chart. The new slide is also available as [standalone PowerPoint](model-ranking-slide.pptx), [offline HTML](model-ranking-slide.html), and a [PNG preview](model-ranking-slide.png). Both slide formats link to [the full report](index.html), using the same local-link conventions described above.

On 2026-10-18, the user selected **joint-tracking evidence first** as the ranking criterion. All 22 catalog entries appear once. Only the two pose outputs support a numerical comparison of joint coverage: MediaPipe Pose Full ranks first, with leg chains on seven images and knees on eight; PoseNet follows, with three and four. The generator sorts these two by leg-chain coverage, then knee coverage. The other entries are grouped as spatial specialists, semantic presence, classification/segmentation, unsupported, and not run; each group is alphabetical and unranked. This is a presentation order for the selected task, not a cross-model accuracy or speed ranking, and does not approve a production model. Dashes mean no measured joint output, rather than zero detections.

The chart explains all six entries without image inference: HSEmotion needs a face crop and predicts emotion; Laya 421M and Laya Multilingual 322M are text-only; the proposed MediaPipe-landmark classifier has no trained checkpoint; and the SelfJev FP32 and Clef Flash BF16 RAM guards refused loading under the available memory during this run. The guard numbers are read from the retained records and remain estimates, not measured memory peaks or crashes. The slide states that the retained benchmark has zero trial errors. SmolVLM's and Vision-Jev's 40 positive answers are labeled as answers, not correct detections.

Regenerate the new slide and combined deck with [the ranking generator](../../experiments/render_benchmark_ranking.cjs), after installing the same dependency as the summary generator:

```powershell
node experiments/render_benchmark_ranking.cjs
```

Verification on 2026-10-18: Claude independently reviewed the comparison method and all six unsupported/not-run reasons, including both RAM calculations. The generator checks all 22 catalog identities, all 220 trial dispositions, and the two uniform-yes semantic results. Chromium checks confirmed every model row, desktop and phone layouts without overflow or script errors, keyboard access, and the full-report link; the PNG was visually inspected. HyperFrames reported zero lint, runtime, and layout findings, with all 730 sampled text contrast checks passing. PowerPoint package inspection confirmed one slide in the standalone file and two in the combined deck, all 22 editable model labels, notes, and the report hyperlinks. The combined deck's first-slide XML matches the original summary exactly. Desktop PowerPoint rendering remains untested on this machine.

## Report files

[results.json](results.json) contains the verified catalog and completed assessment records. The [execution harness](../../experiments/benchmark_seated_models.py), [vision adapters](../../experiments/seated_benchmark_vision.py), and [semantic adapters](../../experiments/seated_benchmark_hf.py) define the inference protocol. The [assembler](../../experiments/assemble_seated_benchmark.py) preserves observed dispositions, fills missing pairs as `not_run`, records source hashes, and removes private runtime paths. The [report generator](../../experiments/render_seated_benchmark.py) and [HTML template](../../experiments/seated_benchmark_template.html) render the comparison with source credits, explicit output types, recorded answers and summaries, and spatial overlays when available. These reporting tools do not execute inference or create measurements. The result provenance retains the catalog snapshot hash, image hashes, checkpoint verification, and pinned source references; assembly-time local source hashes do not prove which code revision an earlier remote process loaded.

Regenerate from the repository root with Python 3.12:

```powershell
python experiments/render_seated_benchmark.py Wiki/model-benchmark/results.json Wiki/model-benchmark/index.html
```

The HTML embeds the supplied result data and uses relative paths to the ten photographs. Open it from this checkout to retain the images. No web server or network connection is needed to view the report.

## Questions

<a id="sh-q-007--remote-model-access"></a>

### SH-Q-014 — Remote model access

**Resolved on 2026-10-17 for access and catalog discovery.** The user granted folder permissions and restored authentication. The remote project and inventory can now be read. The inventory establishes 22 catalog entries, including 21 released models and one proposed, untrained classifier; it does not establish 22 runnable image models.

**Original context:** The first SSH account could not read the model folder. After permissions were granted, a connection reset interrupted inventory reading. The question was whether restored authentication would expose the reported models and usable runners for [the fixed image selection](selection.json).

**Resolution and follow-through:** Reauthenticated access to the existing checkout and its inventory was sufficient; no alternative installation or broader permission grant was needed. [SH-T-070](../plan.md#workstream-g--data-validation-and-benchmarks) is complete, with runtime compatibility, feature support, measured outcomes, and explicit non-run reasons recorded in [the final report](index.html). Ground-truth accuracy and clinical validation remain outside this comparison.
