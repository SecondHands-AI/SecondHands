# Clinical performance tests for MotionVitals

**Status:** proposal supplied on 2026-10-17. It recommends a library of established physical-performance tests, with camera-derived extras kept exploratory. It is not a team decision, a clinical validation, or a change to the current build. The hackathon scope remains the supervised five-times sit-to-stand path in the [team specification](TEAM_PROJECT_SPEC.md). [SH-Q-008](../motionvitals-decision.md#sh-q-008--primary-protocol-for-the-demonstration) still chooses the demonstration protocol.

The recommendation is to automate established clinical tests rather than invent a new digital biomarker during the hackathon. The longer platform would measure physical function as a clinically meaningful outcome, with different test combinations for different diseases, trials, and interventions.

## Three levels

| Level | What it is | Evidence required |
| --- | --- | --- |
| Established clinical tests | Standardized assessments such as sit-to-stand, gait speed, and the Short Physical Performance Battery (SPPB) | Substantial published clinical use already exists for the tasks themselves |
| Digital measurements | Camera-derived parameters such as movement velocity, transition time, asymmetry, and movement variability | Measurement validation on this system, in a stated population and setting |
| Clinical trial endpoints | Prespecified changes in those measurements, used to evaluate treatment efficacy, safety, or functional outcomes | Evidence that the measurement is fit for that trial use |

These three rows are this proposal's product framing. The FDA's August 2026 paper on digitally derived measures does not use these labels. It treats a digitally derived measure as something that may serve as a clinical outcome assessment, a biomarker, or part of a multimodal endpoint, and it separates context of use, verification, validation, usability, and sources of error. That paper is a considerations document, not an authorization of MotionVitals. The maintained reading is in the [evidence review](02_CLINICAL_EVIDENCE_AND_REGULATORY.md#d-measurement-taxonomy). [FDA paper, PDF; S5](https://www.fda.gov/media/194348/download). [FDA topic page](https://www.fda.gov/medical-devices/digital-health-center-excellence/key-considerations-development-and-use-digitally-derived-measures-clinical-investigations-fda-paper).

## Tests to target

Feasibility is the author's judgment for the Snapdragon laptop and the available cameras. It is not a measured result. Five of five means a small space and a small set of movement transitions. Lower scores mean a marked walking course, longer tracking, or several components.

| Test | What it measures | Established clinical applications named in the proposal | Author feasibility judgment |
| --- | --- | --- | --- |
| Five-times sit-to-stand (5xSTS) | Time needed to stand and sit five times | Sarcopenia, frailty, oncology, rehabilitation | 5 of 5 |
| 30-second chair stand | Number of complete stands in 30 seconds | Geriatrics, muscle function, rehabilitation | 5 of 5 |
| Timed Up and Go (TUG) | Time to stand, walk 3 m, turn, return, and sit | Mobility impairment, geriatric assessment, rehabilitation | 4 of 5 |
| 4-meter gait speed | Walking speed in meters per second | Frailty, sarcopenia, geriatric oncology | 4 of 5 |
| Short Physical Performance Battery (SPPB) | Composite of gait speed, balance, and chair stands, scored 0 to 12 | Aging, frailty, oncology, muscle-function studies | 3 of 5 |
| Six-minute walk test (6MWT) | Distance walked in six minutes | Heart failure, pulmonary hypertension, COPD, rehabilitation | 2 of 5 |

The first two tests fit a small space. The camera has to recognize sit-to-stand and stand-to-sit transitions. TUG and gait speed need a measured walking course and tracking for the whole walk. Depth may add spatial information. It is not required for the chair-stand tests. The NIH publishes a standardized SPPB protocol and scoring resources. [NIA SPPB page; S27](https://www.nia.nih.gov/research/labs/leps/short-physical-performance-battery-sppb). [NIH resource page; S27](https://research.nih.gov/research/resource/short-physical-performance-battery-sppb).

**Platform order in this proposal:** 5xSTS and the 30-second chair stand first, then TUG and gait speed.

**Hackathon order in the same proposal:** 5xSTS is essential. Add TUG if the team has time and space. Treat SPPB as a later platform capability unless balance, gait speed, and chair stands all run reliably. The 30-second chair stand is in the platform order and is not named as the second hackathon test. [SH-Q-008](../motionvitals-decision.md#sh-q-008--primary-protocol-for-the-demonstration) already asks whether the demonstration is 5xSTS, the 30-second chair stand, or both.

## Published reference values

These references make a result readable against an existing clinical framework. They are population-specific. They are not validated cutoffs for cancer cachexia, and they are not validated for this camera system.

| Assessment | Published reference | What the source says |
| --- | --- | --- |
| 5xSTS | More than 15 seconds for five rises | EWGSOP2 cut-off for low muscle strength. [Cruz-Jentoft et al., 2019; S24](https://doi.org/10.1093/ageing/afy169) |
| Gait speed | 0.8 m/s or slower | EWGSOP2 cut-off advised as an indicator of severe sarcopenia, in the low-performance row of its cut-off table. It is not a standalone label of low physical performance. [S24](https://pmc.ncbi.nlm.nih.gov/articles/PMC6322506/) |
| SPPB | 8 points or lower | EWGSOP2: a score of 8 or lower indicates poor physical performance. Maximum score is 12. [S24](https://pmc.ncbi.nlm.nih.gov/articles/PMC6322506/) |
| TUG, fall-risk screen | 12 seconds or longer | CDC STEADI: an older adult who takes 12 seconds or longer is at risk for falling. [STEADI TUG sheet; S25](https://www.cdc.gov/steadi/media/pdfs/STEADI-Assessment-TUG-508.pdf) |
| TUG, EWGSOP2 | 20 seconds or longer | EWGSOP2 Table 3 lists this separate cut-off, citing Bischoff 2003. The supplied list named only the CDC figure. [S24](https://pmc.ncbi.nlm.nih.gov/articles/PMC6322506/table/afy169TB3/) |
| Gait-speed change | About 0.05 m/s | Perera et al., 2006: best initial estimate of a small meaningful change in older adults. The same paper's substantial estimate is about 0.10 m/s. [S26](https://pubmed.ncbi.nlm.nih.gov/16696738/) |
| SPPB change | 1 point | Perera et al., 2006: best initial estimate of a substantial meaningful change. The small estimate is about 0.5 points. The supplied list named the substantial figure. [S26](https://pubmed.ncbi.nlm.nih.gov/16696738/) |

The 30-second chair stand has no single cutoff in this proposal. CDC STEADI scores it against age and sex norms. A below-average count is the fall-risk flag, not one number for every adult.

Established scores are coarse. Individual rise times and movement variability could be more sensitive. Whether they are more clinically meaningful is not shown.

## Diseases

Regulatory acceptance of a performance measure as an endpoint depends on the disease, the trial design, and the specific tool. The 2018 ASCO geriatric-oncology guideline summary says to consider an objective physical-performance measure such as SPPB, TUG, or gait speed when assessing function in adults 65 and older who are receiving chemotherapy. That is a consideration beside instrumental activities of daily living, not a requirement that every patient complete these tests. A 2023 ASCO update of the same topic exists and was not re-abstracted here. [Mohile et al., 2018; S28](https://pmc.ncbi.nlm.nih.gov/articles/PMC6041128/). [2023 update](https://ascopubs.org/doi/10.1200/JCO.23.00933).

| Clinical indication | Relevant tests named here | Complementary outcomes named here | Commercial relevance named here |
| --- | --- | --- | --- |
| Cancer cachexia | 5xSTS, SPPB, gait speed | Body weight, CT muscle mass, mechanism-specific GDF-15, patient-reported function | Pharmaceutical trials evaluating functional benefit |
| Sarcopenia and frailty | 5xSTS, 30-second chair stand, SPPB, gait speed | DXA or CT muscle quantity, grip strength | Aging research, clinical trials, rehabilitation |
| Geriatric oncology | TUG, gait speed, SPPB | Geriatric assessment, functional status, treatment tolerability | Oncology clinics and clinical trials |
| Multiple sclerosis | Timed 25-foot walk, balance assessments | MSFC, EDSS, patient-reported mobility | Neurology drug development |
| Parkinson's disease | Timed walking, movement initiation and turning | MDS-UPDRS assessments | Neurology trials and longitudinal monitoring |
| Cardiopulmonary disease | 6MWT, gait speed | Disease-specific cardiac or pulmonary measurements | Heart failure, COPD, and pulmonary hypertension trials |

**Preference in this proposal:** position the technology around muscle function and physical performance, with two applications.

Sarcopenia supplies the published benchmarks above, including the 15-second chair-rise cut-off and gait speed. That is a direct way to show a measured movement next to an existing framework.

Cancer cachexia is the clinical-trial story. The Phase II ponsegromab trial enrolled 187 patients with cancer cachexia and elevated GDF-15. Body weight was the primary endpoint. Secondary domains included digitally measured physical activity. It was not a trial of a camera sit-to-stand test. [Groarke et al.; S3](https://www.nejm.org/doi/10.1056/NEJMoa2409515). The [evidence review](02_CLINICAL_EVIDENCE_AND_REGULATORY.md#b-ponsegromab-complementary-domains) keeps the limits: activity in daily life and a supervised performance task are complementary, and GDF-15 in that trial was tied to the drug's mechanism and to who was enrolled. Do not market GDF-15 as a universal cachexia surrogate.

The opportunity stated here is to ask whether a treatment's biological effects are accompanied by a change in physical performance.

## What the camera should measure

This is the measurement list for the engineers who own counting, timing, and ExecuTorch execution.

| Measurement | Established outcome or exploratory feature | Technical priority in this proposal |
| --- | --- | --- |
| Number of completed chair stands | Established test output | Essential |
| Total completion time | Established test output | Essential |
| Individual sit-to-stand transition time | Exploratory digital feature | High |
| Individual stand-to-sit transition time | Exploratory digital feature | High |
| Movement velocity | Exploratory digital feature | Medium |
| Range of motion | Exploratory digital feature | Medium |
| Movement variability across repetitions | Exploratory digital feature | Medium |
| Gait speed | Established test output | Next |
| Postural sway | Exploratory quantitative feature in this implementation | Later |

The two essential measures are repetition count and completion time. Individual transition times are the first extras, because they show more than a stopwatch. Depth-derived 3D measures wait until 3D tracking is reliable. The current [team specification](TEAM_PROJECT_SPEC.md#outside-scope) still keeps additional assessments outside the hackathon build.

## Engineering targets proposed here

These are development targets for controlled tests. They are not measured results and not clinical-validity claims. A few successful volunteer demonstrations would show technical feasibility only.

The [engineering specification](03_TECHNICAL_SPECIFICATIONS.md#testing-and-acceptance) already proposes its own gates. Where the two differ, that specification stays the build gate until the team changes it. Counting there is an exact count on ten held-out demonstrations, not a 95 percent rate. Latency there is a proposed p95 inference of 100 ms or less, not 200 ms per cycle.

| Benchmark | Target suggested in this proposal |
| --- | --- |
| Repetition counting | At least 95 percent of repetitions correctly identified in controlled tests |
| Timing accuracy | Within 0.5 seconds of manually reviewed reference timing |
| Movement detection | At least 90 percent sensitivity for predefined transitions in controlled testing |
| False detections | Report false positives separately, including during unrelated movements |
| Response latency | Aim for under 200 ms per inference cycle, if feasible |
| Offline processing | All core inference performed locally |
| ExecuTorch | Demonstrate actual `.pte` execution on the Snapdragon laptop |
| Qualcomm acceleration | Verify and document NPU use if it is achieved |
| Reproducibility | Repeat the assessment and report agreement with the reference measurement |

Later clinical development would need a fixed camera position, repeatability studies, agreement with reference assessors, an estimate of measurement error, and prospective validation in the intended patients. The FDA paper cited above is the relevant considerations document for that later work.

## Three ways to pitch it

### Option A — Digital functional biomarkers for clinical trials

**Audience:** pharmaceutical companies developing treatments for cancer cachexia, sarcopenia, and related conditions.

**Demonstration:** automated 5xSTS, with longitudinal comparison and illustrative biological biomarkers.

This option matches a clinical-trial endpoint story. Illustrative biomarkers must stay labeled as imported examples, as the [team specification](TEAM_PROJECT_SPEC.md#clinical-trial-demonstration-and-final-pitch) already requires.

### Option B — Frailty assessment

**Audience:** geriatric oncology clinics, rehabilitation centers, and aging-research groups.

**Demonstration:** automated 5xSTS, then TUG or gait speed, compared with the published reference values above.

This option is the more immediate clinical workflow.

### Option C — Neurological function

**Audience:** neurology drug developers and rehabilitation researchers.

**Demonstration:** standardized movement tasks with speed, timing, and variability.

Multiple sclerosis or Parkinson's use would need disease-specific measurement validation. This option is later.

## Recommendation for the hackathon

Combine A and B. Present MotionVitals as a digital functional-assessment platform for clinical trials. Muscle function, sarcopenia, and oncology are the first applications.

Build the demonstration as:

1. **Five-times sit-to-stand.** Essential.
2. **Timed Up and Go.** Add only if time and space allow.
3. **SPPB.** Later, unless all three components work reliably.

The output described here is a physical-performance profile: standard test results, exploratory movement measures, and a comparison with the relevant published reference. A further screen would place those measurements next to biological and imaging biomarkers in a trial layout.

The differentiator stated in this proposal is not that a camera can time a chair stand. It is the chance to standardize functional measurements, keep richer movement data, and carry them into a drug-development record with on-device AI.

The EMA has qualified stride velocity 95th centile, from a wearable, as a primary endpoint in specified ambulatory Duchenne muscular dystrophy studies. That is a precedent for digitally measured physical function in one context. It does not validate MotionVitals or any camera-derived score. [EMA qualification opinion; S8](https://www.ema.europa.eu/en/documents/scientific-guideline/qualification-opinion-stride-velocity-95th-centile-primary-endpoint-studies-ambulatory-duchenne-muscular-dystrophy-studies_en.pdf).

**Build decision this proposal would make now:** engineers prioritize 5xSTS automation, accurate timing, and actual ExecuTorch execution. The medical story can emphasize sarcopenia or cancer cachexia without changing that prototype. [SH-Q-007](../motionvitals-decision.md#sh-q-007--positioning-for-the-pitch) still owns the pitch choice.

## What this page does not do

No test was implemented. No cutoff was adopted as a MotionVitals pass mark. Feasibility ratings were not timed on the laptop. The [ten-test camera list](../requirements/skeletal-medical-tests.md) remains a separate inventory and does not select a protocol.
