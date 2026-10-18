# MotionVitals AI — business case for the pitch

Prepared 18 October 2026. USD unless noted. Published findings, hypotheses and illustrative assumptions are distinguished below. No MotionVitals sales, validated clinical outcomes, observed cost savings or pricing have been established.

## The purchasing case

The initial buyer is a pharmaceutical/biotechnology sponsor's clinical-development or clinical-operations team, with a CRO as deployer or channel. The product is a study-level functional-assessment workflow with scoped deployment, data services and support. Scientific champions include endpoint and clinical-outcome-assessment leads. Procurement also depends on information security, quality and data management.

Three value drivers: less administration/documentation work; more consistent protocol application and visible quality issues; potentially more informative longitudinal measurements. The first two require workflow and measurement validation. The third requires disease- and use-specific evidence. None establishes a reduction in trial size, development time or drug failure for this prototype.

## Published financial context

DiMasi et al. (2024) modeled changes in expected net present value (eNPV) associated with digital endpoints. Its abstract reports Phase II gains of $2.2–$3.3 million and 32–48% ROI per indication. Table 4 includes CNS at $2.086 million/30.5%, cardiovascular at $2.214 million/32.4%, and diabetes at $3.256 million/47.7%. Use approximately **$2.1–$3.3 million and 30–48%** to reflect all table entries; footnote the abstract's narrower range. Phase III findings were approximately $27–$40 million and four-to-six-times investment. These are model outputs in 2023 dollars, based on trial-duration/enrollment associations and implementation-cost assumptions. They are neither cash saved on a single assessment nor MotionVitals results. [Published study](https://pmc.ncbi.nlm.nih.gov/articles/PMC11284240/)

Keep three quantities separate: sponsor development-program value; study assessment operating costs; supplier revenue. Do not add eNPV gains to operating savings or treat modeled sponsor benefit as the addressable software market. Use the paper to explain the strategic relevance of better measurement, then test the actual product's economics independently.

## What a test really costs

| Benchmark | Verified observation | Proper use |
| --- | --- | --- |
| Timed Up and Go | Instrument listed as free; administration under three minutes | Manual tests can be inexpensive. Instrument cost is not full workflow cost. [RehabMeasures](https://www.sralab.org/rehabilitation-measures/timed-and-go) |
| UVA research assessments | Six-minute walk and sit-to-stand researcher costs are quote-only on the current rate page | Obtain comparable site quotes; no defensible universal dollar price from this page. Do not substitute CPET or community exercise prices. [UVA rates](https://med.virginia.edu/exercise-physiology-core-laboratory/rates/) |
| Staff labor proxy | BLS lists physical therapists' median annual pay as $102,760 in May 2025; divided by 2,080 hours ≈ $49.40/hour | Wage proxy only, not loaded research-coordinator cost, reimbursement or a billable rate. The model's $60/hour remains an assumption. [BLS](https://www.bls.gov/ooh/healthcare/physical-therapists.htm) |
| $100 per assessment | User-proposed planning scenario, not a verified minimum or quotation | At 800 assessments, $80,000 is baseline spending if the whole comparable workflow costs $100. It is not automatically savings or software revenue. |

A useful site quote must specify setup, instruction, supervised test, documentation, review, training, space/equipment, repeats and sponsor overhead. Distinguish a standalone test, a battery, an entire visit, reimbursement and a research service charge. The same staff may do several tests in one visit; do not charge the visit overhead repeatedly.

For a $100 workflow, if only 10%, 25% or 50% is genuinely avoidable, the corresponding gross opportunity over 800 assessments is $8,000, $20,000 or $40,000 before software/deployment and replacement work. These percentages are sensitivity inputs, not measured automation performance. With the $23,000 implementation assumption below, net results would be −$15,000, −$3,000 or +$17,000. This is a separate top-down sensitivity and must not be added to the labor model.

## One multicenter Phase II scenario

Use the simpler no-repeat version on screen. It avoids assuming automation already reduces failed assessments.

| Input | Illustrative assumption |
| --- | ---: |
| Patients | 200 |
| Sites | 10 |
| Assessment visits per patient | 4 |
| Scheduled assessments | 800 |
| Conventional staff time, entire comparable workflow | 12 min/assessment |
| Automated staff time, including setup/supervision/review | 8 min/assessment |
| Loaded staff cost | $60/hour |
| New hardware | $1,000/site = $10,000 |
| Deployment/training | $500/site = $5,000 |
| Study software allowance | $5,000; hypothetical, not commercial pricing |
| Validation/support allowance | $3,000; pilot placeholder, not full clinical validation budget |
| Repeat-rate improvement | None assumed |

Conventional labor = 800 × 12/60 × $60 = **$9,600**.

Automated labor = 800 × 8/60 × $60 = **$6,400**.

Gross labor saving = **$3,200**, equivalent to 53.3 staff hours. Incremental fixed costs = **$23,000**. Total proposed deployment cost = **$29,400**. Net saving = **−$19,800**. Operating-cost ROI, defined here as net saving divided by total proposed cost, = **−67.35%**. This is not the paper's eNPV ROI metric.

Labor-only break-even = $23,000 ÷ $4 per assessment = **5,750 assessments**, assuming unchanged site count, fixed costs and support. At 6,000 assessments, gross labor saving is $24,000 and net saving is $1,000. This sensitivity does not establish that support remains fixed at scale.

| Sensitivity | Gross labor saving | Fixed deployment cost | Net saving |
| --- | ---: | ---: | ---: |
| 800 assessments, new hardware | $3,200 | $23,000 | −$19,800 |
| 800 assessments, existing compatible hardware | $3,200 | $13,000 | −$9,800 |
| 6,000 assessments, fixed ten sites and support | $24,000 | $23,000 | +$1,000 |
| 800 assessments, no time saving | $0 | $23,000 | −$23,000 |

Commercial implication: a small study with dedicated hardware is unlikely to pay for itself through four minutes of labor savings. Prioritize reusable equipment, repeat deployments, larger assessment volumes and demonstrated data-review benefits. A paid feasibility engagement purchases evidence development; it need not be sold as immediate cost reduction.

The repository's original model additionally assumes one-repeat rates of 10% conventional and 5% automated, producing $3,840 gross labor saving and −$19,160 net saving. Preserve that model as a separate sensitivity; the pitch does not silently replace its inputs or imply the repeat improvement is observed. Its source is `SecondHands/Wiki/MotionVitals AI/roi_model.py` and `roi_inputs.json`.

Both models omit full product R&D, formal clinical-validation programs, security certification, taxes, financing and unscoped integrations. Neither is a company profit forecast. Measure cost per usable record, alongside failure rates and reviewer burden, rather than only cost per attempted test.

## Market assumptions and company economics

Build the initial serviceable market from identifiable studies with suitable performance assessments, supported geographies, willing sponsors and feasible procurement. Disease prevalence and total pharmaceutical R&D spending are not a software TAM.

Annual trial revenue = contracted studies × study license + separately scoped deployment/assessment service revenue. Keep one-time services distinct from recurring software and do not call all study-contract revenue ARR. For example, 10 studies at a hypothetical $25,000 license would produce $250,000 license bookings, not a verified forecast or a proposed price. Service delivery costs would still need deduction.

Model gross margin from license/services revenue less hardware supplied, onboarding, integration, per-assessment processing/review, site support and study delivery. Model operating profit separately after engineering, clinical evidence, quality/regulatory, sales and administration. Do not announce a margin, customer-acquisition cost, payback or break-even year without inputs.

| Expansion | Buyer and revenue unit to test | Market-sizing unit | Evidence gate |
| --- | --- | --- | --- |
| Clinical trials | Sponsor/CRO; study license and services | Eligible studies × achievable price × attainable penetration | Protocol fit, analytical validation, usability, usable data and repeat procurement |
| Frailty-related function | Geriatric/oncology services; site or service-line contract | Reachable sites × annual contract value | Population-specific interpretation and workflow/clinical utility |
| Physical therapy | Rehab practices/networks; clinic subscription or assessment contract | Reachable clinics × annual contract value | Reliable change measurement, documentation savings and clinical intended-use review |
| General wellness | Wellness programs; organization license | Reachable programs × annual contract value | Non-medical intended use, safe usability and willingness to pay |

Do not sum overlapping populations or count the same organization twice without separate, incremental budgets. Expansion reduces duplicated engineering only where components truly transfer; protocol development, validation, support and sales remain incremental costs.

## Supporting clinical and regulatory evidence

Anamorelin's ROMANA studies showed lean-body-mass improvement without significant handgrip benefit. EMA's refusal also included safety-data concerns, so the outcome cannot be attributed to function alone. This is the opening example; no claim that MotionVitals could have changed it. [ROMANA](https://pubmed.ncbi.nlm.nih.gov/26906526/) · [EMA Adlumiz](https://www.ema.europa.eu/en/medicines/human/EPAR/adlumiz)

The 187-participant Phase II ponsegromab study included weight, symptoms and physical activity. It supports measuring complementary patient outcomes; passive activity and a supervised chair-rise test measure different things. Keep it in backup discussion. [NEJM](https://www.nejm.org/doi/10.1056/NEJMoa2409515)

Bertrand et al., January 2026, enrolled 228 adults and compared a LiDAR-enabled iPad application with simultaneous certified exercise-physiologist scoring. Reported 5xSTS ICC was 0.995; overall technical recording loss was 3.1%. This is another system's supervised-study result, not MotionVitals performance. ICC alone is not individual timing error or proof of home-use validity. [PLOS Digital Health](https://journals.plos.org/digitalhealth/article?id=10.1371/journal.pdig.0001172)

FDA's DHT guidance supports a fit-for-purpose evidence approach; EMA's 2023 SV95C qualification provides a specific wearable/Duchenne precedent, not blanket approval of digital measurements. [FDA DHT guidance](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/digital-health-technologies-remote-data-acquisition-clinical-investigations) · [EMA qualification](https://www.ema.europa.eu/en/documents/scientific-guideline/qualification-opinion-stride-velocity-95th-centile-primary-endpoint-studies-ambulatory-duchenne-muscular-dystrophy-studies_en.pdf)

Frailty and PT claims require their own intended-use analysis. FDA's January 2026 wellness guidance concerns low-risk healthy-lifestyle uses; it is not an exemption for a medical function relabeled as wellness. [FDA wellness guidance](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/general-wellness-policy-low-risk-devices)

## What the pilot must establish

Measure all attempted assessments, independent count/timing agreement, absolute error, unusable-record rate, subgroup/site variability, total staff minutes, review time, training and support. Test deployment on the actual hardware. Agree commercial acceptance criteria with the buyer. No outreach or purchase commitment has been made as part of this work.
