# MotionVitals AI — judging alignment

The local attendee-slide transcription records 40/25/15/10/10, totaling 100 points. The official page could not be retrieved in this review. Treat the photograph-derived record as the available source, not independently reverified live rules. [Attendee guide](https://hackersquad.io/decks/executorch-oct1718#judging). Repository owner: `SecondHands/Wiki/hackathon/judging-criteria.md`.

| Criterion | Weight | Where addressed | Current gap / fastest useful improvement |
| --- | ---: | --- | --- |
| Use case and impact | 40 | Screens 1, 4, 5; sponsor workflow, realistic economics, expansion | No buyer validation. State an explicit paid-feasibility hypothesis and concrete pilot acceptance measures. |
| Technical implementation | 25 | Screen 2 and 100-second demo; pose-export evidence | Component tests do not establish integrated assessment. Show a real connected run only if already available; otherwise show boundaries honestly. |
| On-device AI and efficiency | 15 | Actual model/backend evidence; local architecture | No verified Snapdragon benchmark or NPU trace in reviewed files. Capture actual runtime evidence and one sustained benchmark before recording if possible. |
| Deployment and documentation | 10 | Repository source, export script, reproducible evidence | README retains stale positioning; Wiki index contains merge markers. Give judges a short verified entry route and avoid implying these issues are fixed. |
| Presentation and demonstration | 10 | Five screens, 4:40 script, labeled fallback | Rehearse screen transitions; ensure synthetic examples cannot be confused with live results. |

## Three strongest elements

1. Specific clinical problem: biological change does not necessarily establish improved function. The sponsor is identifiable.
2. Concrete engineering foundation: recorded pose-model export through ExecuTorch, a working interface implementation and explicit scoring/workflow intent.
3. Disciplined platform expansion: trials first; frailty-related function and PT next; separate wellness scope, with economics and evidence gates.

## Three greatest risks

1. **Integration evidence:** the attractive interface and the ExecuTorch result are separate. This can cost technical and efficiency points. Never edit footage to imply integration.
2. **Measurement definition:** fifth-standing and fifth-sitting endpoints conflict. Resolve before claiming a clinical score or comparing reference values.
3. **Commercial evidence:** manual tests can be cheap; the small-study model loses money. Buyer interviews, reuse economics and measured review burden are essential. A generic eNPV paper does not validate willingness to pay.

## Improvements without major new engineering

Rehearse one existing path; capture its exact runtime and backend; show the output's source label; document known limitations; prepare a clean repository entry link; correct misleading labels in the recording; use the existing real interface instead of new mockups; show the full cost assumptions. If target-device proof is absent, retain the component-demo script and accept that the technical story is incomplete.

This review assigns no speculative judge score. The video can be clear and credible while the build remains a prototype.
