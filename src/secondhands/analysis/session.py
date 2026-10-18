"""Feed `Keypoints` frames through smoothing, angles, and a counter into a session summary."""

from dataclasses import dataclass
from statistics import mean, median
from typing import Any

from secondhands.perception.base import Keypoints

from .angles import ExponentialSmoother, MedianOfThree, RangeCalibrator, Slope, features
from .balance import BalanceHoldTimer, BalanceThresholds
from .gait import Course, GaitSpeedTimer, GaitThresholds, walk_features
from .reps import SitToStandCounter, SitToStandThresholds, SquatCounter, SquatThresholds
from .scorers import BalanceHold, ChairStand30, FiveTimesSitToStand, TwoMinuteStep
from .steps import StepTestCounter, StepTestThresholds, limb_features
from .tug import TugThresholds, TugTimer

# Timers that read the ankles along an operator-marked course (`gait.Course`) besides the
# smoothed leg drop: the four-metre gait speed and the timed up and go.
WALK_COUNTERS = ("gait", "tug")
# Counters that read per-limb positions straight from the keypoints (no leg-drop
# smoothing or range calibration): the step test and the balance holds.
POSE_COUNTERS = ("step", "balance")
THRESHOLD_FIELDS = {
    "sit_to_stand": "sit_to_stand",
    "squat": "squat",
    "gait": "gait",
    "tug": "tug",
    "step": "step",
    "balance": "balance",
}


@dataclass(frozen=True)
class Protocol:
    """Thresholds the analysis needs until brief D2 supplies a loader."""

    name: str
    exercise: str
    counter: str
    sit_to_stand: SitToStandThresholds = SitToStandThresholds()
    squat: SquatThresholds = SquatThresholds()
    gait: GaitThresholds = GaitThresholds()
    tug: TugThresholds = TugThresholds()
    course: Course | None = None
    step: StepTestThresholds = StepTestThresholds()
    balance: BalanceThresholds = BalanceThresholds()
    variant: str = ""
    target_reps: int | None = None
    window_s: float | None = None
    threshold_s: float | None = None
    calibrate: bool = True
    min_range: float = 0.15

    @property
    def thresholds_field(self) -> str:
        """The name of the thresholds dataclass field the counter uses."""
        return THRESHOLD_FIELDS[self.counter]


PROTOCOLS: dict[str, Protocol] = {
    "cs-30": Protocol("cs-30", "chair_stand", "sit_to_stand", window_s=30.0),
    "5xsts": Protocol("5xsts", "chair_stand", "sit_to_stand", target_reps=5, threshold_s=15.0),
    "squat": Protocol("squat", "squat", "squat"),
    # Walking tests on an operator-marked course; the default lines are a side view with
    # the person walking left to right. The dress run adjusts them (see `gait.Course`).
    "gait-4m": Protocol(
        "gait-4m", "gait", "gait", course=Course("x", 0.2, 0.8, 4.0), calibrate=False
    ),
    "tug": Protocol("tug", "tug", "tug", course=Course("x", 0.3, 0.8, 3.0)),
    # Two-minute step test: Wiki/MotionVitals AI/Protocols/two-minute-step-test-protocol.md
    # (target halfway between knee and hip, right-knee count, 120 s continuous clock).
    "step-2min": Protocol(
        "step-2min", "step_test", "step", step=StepTestThresholds(window_s=120.0), window_s=120.0
    ),
    # Side-by-side stance (SPPB balance item): feet together, hold up to 10 s;
    # Wiki/MotionVitals AI/clinical-performance-library.md (SPPB rows).
    "balance-sbs": Protocol(
        "balance-sbs",
        "balance",
        "balance",
        balance=BalanceThresholds(target_s=10.0),
        variant="side-by-side",
        threshold_s=10.0,
    ),
    # Wiki/MotionVitals AI/Protocols/custom-forward-knee-lift-balance.md: 5 s each side.
    "balance-knee-lift": Protocol(
        "balance-knee-lift",
        "balance",
        "balance",
        balance=BalanceThresholds(target_s=5.0),
        variant="forward-knee-lift",
        threshold_s=5.0,
    ),
    # Wiki/MotionVitals AI/Protocols/custom-side-leg-lift-balance.md: 5 s each side.
    "balance-side-leg": Protocol(
        "balance-side-leg",
        "balance",
        "balance",
        balance=BalanceThresholds(target_s=5.0),
        variant="side-leg-lift",
        threshold_s=5.0,
    ),
}


def thresholds_field(protocol: Protocol) -> str:
    """The `Protocol` field holding the thresholds of its counter."""
    return THRESHOLD_FIELDS.get(protocol.counter, "squat")


class SessionAnalyzer:
    """Accumulate frames into events and a `session_summary`.

    `push(keypoints, t_ms)` returns the events for that frame. Scalar features are passed
    through a median-of-three filter (one-frame glitches) and an exponential smoother
    (`smoothing_ms`, 0 disables it) before the counter sees them. Both are frame-rate
    aware, because the demo laptop runs at 10 to 30 frames per second and the fast
    performers in the team recordings rise in 230 to 450 ms: the median window restarts
    whenever frames are more than `median_gap_ms` apart (so it is off below about 20
    frames per second), and the smoothing time constant defaults to 60 ms, about a
    quarter of the shortest rise, where the 120 ms used for the 60 frames-per-second
    replays ate a 250 ms rise at 55 ms per frame. For chair stands the smoothed leg
    drop is normalized to the person's observed seated and standing levels
    (`Protocol.calibrate`; the `RangeCalibrator` learns them from the peaks and troughs
    of the counter's confirmed stands and sits), and its velocity, measured over at
    least the counter's `velocity_window_ms` of real time, is passed along so a stand is
    only confirmed once the rise has stopped. `set_references(seated, standing)` fixes
    the range from a calibration step instead. Frames without a person or without
    confident hips and knees are gaps: the last smoothed value is held for up to
    `hold_ms` and marked so the counter cannot change state on it; a longer gap inside
    a repetition marks that repetition for review.
    """

    DEFAULT_SMOOTHING_MS = 60.0
    DEFAULT_MEDIAN_GAP_MS = 50.0

    def __init__(
        self,
        protocol: str | Protocol = "cs-30",
        session_id: str = "s-local",
        *,
        smoothing_ms: float = DEFAULT_SMOOTHING_MS,
        median_gap_ms: float = DEFAULT_MEDIAN_GAP_MS,
        min_confidence: float = 0.5,
        hold_ms: float = 1000.0,
        baseline: dict[str, Any] | None = None,
    ):
        self.protocol = PROTOCOLS[protocol] if isinstance(protocol, str) else protocol
        self.session_id = session_id
        self.min_confidence = min_confidence
        self.baseline = baseline
        if self.protocol.counter == "sit_to_stand":
            self.counter = SitToStandCounter(
                session_id, self.protocol.sit_to_stand, self.protocol.exercise
            )
            self.signal = "leg_drop"
        elif self.protocol.counter == "gait":
            self.counter = GaitSpeedTimer(
                session_id, self.protocol.gait, self.protocol.course, self.protocol.exercise
            )
            self.signal = "leg_drop"  # the person signal; the timer itself reads the ankles
        elif self.protocol.counter == "tug":
            self.counter = TugTimer(
                session_id, self.protocol.tug, self.protocol.course, self.protocol.exercise
            )
            self.signal = "leg_drop"
        elif self.protocol.counter == "step":
            self.counter = StepTestCounter(session_id, self.protocol.step, self.protocol.exercise)
            self.signal = "knee_lift"
        elif self.protocol.counter == "balance":
            self.counter = BalanceHoldTimer(
                session_id,
                self.protocol.balance,
                self.protocol.exercise,
                self.protocol.variant or "side-by-side",
            )
            self.signal = "balance"
        else:
            self.counter = SquatCounter(session_id, self.protocol.squat, self.protocol.exercise)
            self.signal = "knee"
        self.walking = self.protocol.counter in WALK_COUNTERS
        self._median = {name: MedianOfThree(median_gap_ms) for name in (self.signal, "trunk_lean")}
        self._smooth = {
            name: ExponentialSmoother(smoothing_ms) for name in (self.signal, "trunk_lean")
        }
        self._slope = Slope(self.protocol.sit_to_stand.velocity_window_ms)
        self._calibrator = (
            RangeCalibrator(self.protocol.min_range)
            if self.protocol.calibrate and self.signal == "leg_drop"
            else None
        )
        self.hold_ms = hold_ms
        self._rise_peak: float | None = None
        self._sit_trough: float | None = None
        self._gap_start: float | None = None
        self._held: float | None = None
        self.frames = 0
        self.frames_with_person = 0
        self.first_ms: float | None = None
        self.last_ms: float | None = None
        self.inference_ms: list[float] = []
        self.events: list[dict[str, Any]] = []

    def push(self, keypoints: Keypoints | None, t_ms: float) -> list[dict[str, Any]]:
        self.frames += 1
        self.first_ms = t_ms if self.first_ms is None else self.first_ms
        self.last_ms = t_ms
        sample = features(keypoints, self.min_confidence)
        if self.walking:
            sample.update(walk_features(keypoints, self.min_confidence))
        if keypoints is not None:
            self.frames_with_person += 1
            self.inference_ms.append(keypoints.inference_ms)
        if self.protocol.counter in POSE_COUNTERS:
            return self._push_limbs(keypoints, sample, t_ms)
        if sample[self.signal] is None:
            # A gap: hold the last smoothed value for up to hold_ms, then report nothing.
            # The counter never changes state on a held value.
            self._gap_start = t_ms if self._gap_start is None else self._gap_start
            held = self._held if t_ms - self._gap_start <= self.hold_ms else None
            sample.update({self.signal: held, "leg_drop_velocity": 0.0, "gap": True})
            sample["trunk_lean"] = self._smooth["trunk_lean"].value
            events = self.counter.step(sample, t_ms)
            self.events.extend(events)
            return events
        self._gap_start = None
        for name in self._smooth:
            median = self._median[name].update(sample[name], t_ms)
            sample[name] = self._smooth[name].update(median, t_ms)
        raw = sample[self.signal]
        if raw is not None:
            velocity = self._slope.update(raw, t_ms)
            sample["leg_drop_raw"] = raw
            if self._calibrator is not None:
                span = (self._calibrator.high or 0) - (self._calibrator.low or 0)
                sample[self.signal] = self._calibrator.update(raw)
                velocity = velocity / span if span > 0 else 0.0
            sample["leg_drop_velocity"] = velocity
        self._held = sample[self.signal]
        if raw is not None:
            self._observe_level(raw)
        events = self.counter.step(sample, t_ms)
        if raw is not None:
            self._commit_levels(events)
        self.events.extend(events)
        return events

    def _observe_level(self, raw: float) -> None:
        """Track the peak of the current rise and the trough of the current sit."""
        state = self.counter.state
        if state in ("rising", "standing"):
            self._rise_peak = raw if self._rise_peak is None else max(self._rise_peak, raw)
        elif state in ("sitting", "seated"):
            self._sit_trough = raw if self._sit_trough is None else min(self._sit_trough, raw)

    def _commit_levels(self, events: list[dict[str, Any]]) -> None:
        """Hand a finished rise or sit to the calibrator; a shallow rise is discarded."""
        for event in events:
            if event["type"] != "phase":
                continue
            if event["phase"] == "sitting":
                if self._calibrator is not None and self._rise_peak is not None:
                    self._calibrator.observe_standing(self._rise_peak)
                self._rise_peak = None
            elif event["phase"] == "rising":
                if self._calibrator is not None and self._sit_trough is not None:
                    self._calibrator.observe_seated(self._sit_trough)
                self._sit_trough = None
            elif event["phase"] == "seated":
                self._rise_peak = None
            elif event["phase"] == "standing":
                self._sit_trough = None

    def _push_limbs(self, keypoints, sample: dict[str, Any], t_ms: float) -> list[dict[str, Any]]:
        """Step and balance counters: per-limb positions, unsmoothed; gaps are flagged."""
        limbs = limb_features(keypoints, self.min_confidence)
        sample.update(limbs)
        sample["core_confidence"] = min(sample["core_confidence"], limbs["limb_confidence"])
        if keypoints is None or limbs["knee_drop_right"] is None or limbs["knee_drop_left"] is None:
            sample["gap"] = True
        events = self.counter.step(sample, t_ms)
        self.events.extend(events)
        return events

    def set_references(self, seated_drop: float, standing_drop: float) -> None:
        """Fix the leg-drop range from a calibration step instead of learning it."""
        if self._calibrator is None:
            raise ValueError("This protocol does not calibrate the leg drop")
        self._calibrator.set_references(seated_drop, standing_drop)

    @property
    def reps(self) -> list[dict[str, Any]]:
        return [event for event in self.events if event["type"] == "rep_event"]

    @property
    def stands(self) -> list[dict[str, Any]]:
        return [event for event in self.events if event["type"] == "stand"]

    def cue(self, t_ms: float | None = None) -> dict[str, Any]:
        """The operator's start cue (TUG "Go"), at `t_ms` or the last frame time."""
        if not isinstance(self.counter, TugTimer):
            raise ValueError("Only the timed up and go takes a start cue")
        event = self.counter.cue(self.last_ms if t_ms is None else t_ms)
        self.events.append(event)
        return event

    def _walk_summary(self) -> dict[str, Any]:
        """The `session_summary` for the walking tests: the timer's result as `score`."""
        score = self.counter.summary()
        return {
            "type": "session_summary",
            "session_id": self.session_id,
            "exercise": self.protocol.exercise,
            "protocol": self.protocol.name,
            "reps": self.counter.reps,
            "cycles": self.counter.reps,
            "median_rep_ms": None,
            "form_score": None,
            "flags": list(score["flags"]),
            "quality": score["quality"],
            "shallow_attempts": sum(1 for e in self.events if e["type"] == "shallow_attempt"),
            "frames": self.frames,
            "frames_with_person": self.frames_with_person,
            "duration_ms": round(self.last_ms - self.first_ms) if self.frames else 0,
            "median_inference_ms": round(median(self.inference_ms), 1)
            if self.inference_ms
            else None,
            "score": score,
            "source": "rules",
        }

    def summary(self) -> dict[str, Any]:
        """The `session_summary`. For chair stands `reps` counts full stands, as the
        clinical protocols do; `cycles` counts completed sit-stand-sit repetitions. The
        walking tests put their timings under `score`."""
        if self.walking:
            summary = self._walk_summary()
            if self.baseline:
                summary["baseline"] = dict(self.baseline)
            return summary
        reps = self.reps
        counted = len(self.stands) if self.signal == "leg_drop" else len(reps)
        depths = [rep["depth_score"] for rep in reps]
        flagged = sum(1 for rep in reps if rep["flags"])
        form_score = round(mean(depths) * (1 - flagged / len(reps) / 2), 3) if reps else None
        flags = sorted({flag for rep in reps for flag in rep["flags"]})
        statuses = [rep["quality"]["status"] for rep in reps]
        if not reps:
            quality = "invalid"
        elif "invalid" in statuses:
            quality = "invalid"
        elif "review" in statuses:
            quality = "review"
        else:
            quality = "pass"
        summary: dict[str, Any] = {
            "type": "session_summary",
            "session_id": self.session_id,
            "exercise": self.protocol.exercise,
            "protocol": self.protocol.name,
            "reps": counted,
            "cycles": len(reps),
            "median_rep_ms": round(median([rep["duration_ms"] for rep in reps])) if reps else None,
            "form_score": form_score,
            "flags": flags,
            "quality": quality,
            "shallow_attempts": sum(1 for e in self.events if e["type"] == "shallow_attempt"),
            "frames": self.frames,
            "frames_with_person": self.frames_with_person,
            "duration_ms": round(self.last_ms - self.first_ms) if self.frames else 0,
            "median_inference_ms": round(median(self.inference_ms), 1)
            if self.inference_ms
            else None,
            "source": "rules",
        }
        if self._calibrator is not None and self._calibrator.low is not None:
            summary["leg_drop_range"] = [
                round(self._calibrator.low, 3),
                round(self._calibrator.high, 3),
            ]
        if self.protocol.counter in POSE_COUNTERS:
            fields = self.counter.summary_fields(self.last_ms)
            summary.update(fields)
            summary["reps"] = fields.get("steps", self.counter.reps)
            if self.protocol.counter == "step":
                summary["score"] = TwoMinuteStep(self.protocol.step.window_s).score(fields)
            else:
                summary["score"] = BalanceHold(
                    self.protocol.variant or "side-by-side",
                    self.protocol.balance.target_s,
                    self.protocol.name,
                ).score(fields)
        if self.protocol.name == "cs-30":
            summary["score"] = ChairStand30(
                self.protocol.window_s or 30.0, self.protocol.sit_to_stand.rise_s
            ).score(self.events)
        elif self.protocol.name == "5xsts":
            summary["score"] = FiveTimesSitToStand(
                self.protocol.target_reps or 5, self.protocol.threshold_s or 15.0
            ).score(self.events)
        if self.baseline:
            summary["baseline"] = dict(self.baseline)
            summary["baseline_delta"] = {
                "reps": counted - int(self.baseline.get("reps", 0)),
                "form_score": round(form_score - float(self.baseline["form_score"]), 3)
                if form_score is not None and self.baseline.get("form_score") is not None
                else None,
            }
        return summary
