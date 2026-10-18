"""Feed `Keypoints` frames through smoothing, angles, and a counter into a session summary."""

from dataclasses import dataclass
from statistics import mean, median
from typing import Any

from secondhands.perception.base import Keypoints

from .angles import ExponentialSmoother, MedianOfThree, RangeCalibrator, features
from .gait import Course, GaitSpeedTimer, GaitThresholds, walk_features
from .reps import SitToStandCounter, SitToStandThresholds, SquatCounter, SquatThresholds
from .scorers import ChairStand30, FiveTimesSitToStand
from .tug import TugThresholds, TugTimer

WALK_COUNTERS = ("gait", "tug")
THRESHOLD_FIELDS = {"sit_to_stand": "sit_to_stand", "squat": "squat", "gait": "gait", "tug": "tug"}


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
}


class SessionAnalyzer:
    """Accumulate frames into events and a `session_summary`.

    `push(keypoints, t_ms)` returns the events for that frame. Scalar features are passed
    through a median-of-three filter (one-frame glitches) and an exponential smoother
    (`smoothing_ms`, 0 disables it) before the counter sees them. For chair stands the
    smoothed leg drop is normalized to the person's observed seated-to-standing range
    (`Protocol.calibrate`), and its velocity is passed along so a stand is only
    confirmed once the rise has stopped. `set_references(seated, standing)` fixes the
    range from a calibration step instead. Frames without a person or without confident
    hips and knees are gaps: the last smoothed value is held for up to `hold_ms` and
    marked so the counter cannot change state on it; a longer gap inside a repetition
    marks that repetition for review.
    """

    def __init__(
        self,
        protocol: str | Protocol = "cs-30",
        session_id: str = "s-local",
        *,
        smoothing_ms: float = 120.0,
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
        else:
            self.counter = SquatCounter(session_id, self.protocol.squat, self.protocol.exercise)
            self.signal = "knee"
        self.walking = self.protocol.counter in WALK_COUNTERS
        self._median = {name: MedianOfThree() for name in (self.signal, "trunk_lean")}
        self._smooth = {
            name: ExponentialSmoother(smoothing_ms) for name in (self.signal, "trunk_lean")
        }
        self._calibrator = (
            RangeCalibrator(self.protocol.min_range)
            if self.protocol.calibrate and self.signal == "leg_drop"
            else None
        )
        self._previous: tuple[float, float] | None = None
        self.hold_ms = hold_ms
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
            sample[name] = self._smooth[name].update(self._median[name].update(sample[name]), t_ms)
        raw = sample[self.signal]
        if raw is not None:
            velocity = 0.0
            if self._previous is not None and t_ms > self._previous[0]:
                velocity = (raw - self._previous[1]) / ((t_ms - self._previous[0]) / 1000)
            self._previous = (t_ms, raw)
            sample["leg_drop_raw"] = raw
            if self._calibrator is not None:
                span = (self._calibrator.high or 0) - (self._calibrator.low or 0)
                sample[self.signal] = self._calibrator.update(raw)
                velocity = velocity / span if span > 0 else 0.0
            sample["leg_drop_velocity"] = velocity
        self._held = sample[self.signal]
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
