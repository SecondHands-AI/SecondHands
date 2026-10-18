"""Four-metre gait speed on a calibrated course: `GaitSpeedTimer` and the `Course` lines.

A single RGB camera gives no metres, so the operator marks the course in the frame: the
start and finish boundaries as two normalised coordinates on one image axis, with the
measured course length in metres from the protocol (4.00 m for gait speed, 3 m for the
timed up and go). From the side the person walks across the frame and the lines are
`x` positions; from the front the person walks toward the camera and the lines are `y`
positions of the feet, with the body-box height growing as the person approaches, which
confirms the direction.

Timing follows the clinician's protocol (`four-meter-gait-speed-protocol.md`, section 3
and section 4): standing start with both feet at the starting boundary, usual pace,
the clock runs from the first foot crossing the start line to one foot completely past
the finish boundary, two timed walks, the faster valid walk selected and never averaged,
speed = course metres / elapsed seconds, and no speed for a missing or nonpositive
time. The camera cannot see the foot lift the manual timer uses, so the start event is
the first ankle crossing the start line; the dress run must compare this with the
stopwatch. The 0.8 m/s reference comes from `BENCHMARKS_AND_EXAMPLE_DATA.md` section 3
(EWGSOP2: at or below 0.8 m/s is low physical performance for older adults).

A crossing is detected when either ankle's coordinate passes the line in the walking
direction, confirmed once it is a hysteresis band past the line; the event time is the
first frame past the line itself. Frames without confident ankles are gaps: they never
change state, and a gap longer than `gap_review_ms` inside a walk marks that trial for
review (protocol section 5: an uncertain timing event is reported, not interpolated).
"""

from dataclasses import asdict, dataclass, field
from typing import Any

from secondhands.perception.base import Keypoints

from .reps import SOURCE, _Counter, _RepTrace

GAIT_REFERENCE_SPEED_M_S = 0.8
GAIT_REFERENCE_SOURCE = (
    "EWGSOP2 (doi:10.1093/ageing/afy169): gait speed at or below 0.8 m/s is low physical "
    "performance; see BENCHMARKS_AND_EXAMPLE_DATA.md section 3"
)


@dataclass(frozen=True)
class Course:
    """Two timing lines on one normalised image axis and the measured distance between them.

    `axis` is `"x"` for a side view (the person walks across the frame) or `"y"` for a
    frontal view (the person walks toward the camera, feet moving down the frame).
    `start` and `finish` are normalised coordinates in [0, 1]; the walking direction is
    from `start` to `finish`. `band` is the hysteresis past a line before a crossing is
    confirmed. `metres` is the measured floor distance between the two lines.
    """

    axis: str = "x"
    start: float = 0.2
    finish: float = 0.8
    metres: float = 4.0
    band: float = 0.02

    def __post_init__(self):
        if self.axis not in ("x", "y"):
            raise ValueError("Course axis must be 'x' or 'y'")
        if not (0 <= self.start <= 1 and 0 <= self.finish <= 1):
            raise ValueError("Course lines must be normalised coordinates in [0, 1]")
        if abs(self.finish - self.start) <= 2 * self.band:
            raise ValueError("Course lines must be further apart than twice the band")
        if self.metres <= 0 or self.band < 0:
            raise ValueError("Course metres must be positive and the band nonnegative")

    @property
    def direction(self) -> float:
        """+1 when the finish coordinate is larger than the start, else -1."""
        return 1.0 if self.finish > self.start else -1.0

    def past(self, line: float, coordinate: float) -> float:
        """How far `coordinate` is beyond `line` in the walking direction (negative = before)."""
        return self.direction * (coordinate - line)

    @classmethod
    def from_options(cls, options: dict[str, Any] | None, base: "Course | None" = None) -> "Course":
        """A course from a JSON object, with `base` supplying the fields not given."""
        current = asdict(base or cls())
        if options is None:
            return cls(**current)
        if not isinstance(options, dict):
            raise ValueError("Course must be an object")
        for key, value in options.items():
            if key not in current:
                raise ValueError(f"Unknown course field {key!r}")
            if key == "axis":
                if value not in ("x", "y"):
                    raise ValueError("Course axis must be 'x' or 'y'")
                current[key] = value
            elif isinstance(value, bool) or not isinstance(value, int | float):
                raise ValueError(f"Course field {key!r} must be a number")
            else:
                current[key] = float(value)
        return cls(**current)


@dataclass(frozen=True)
class GaitThresholds:
    """Timing parameters for the four-metre walk; the course lines live on the protocol."""

    min_phase_ms: int = 100
    gap_review_ms: int = 1000
    ready_ms: int = 500
    trials: int = 2
    reference_speed_m_s: float = GAIT_REFERENCE_SPEED_M_S
    min_core_confidence: float = 0.5

    def __post_init__(self):
        if self.min_phase_ms < 0 or self.gap_review_ms < 0 or self.ready_ms < 0:
            raise ValueError("Durations must be nonnegative")
        if self.trials < 1 or self.reference_speed_m_s <= 0:
            raise ValueError("Need at least one trial and a positive reference speed")


def walk_features(keypoints: Keypoints | None, min_confidence: float) -> dict[str, Any]:
    """Ankle positions and the body-box height for the walking counters.

    Ankles are normalised `(x, y)` pairs or `None` below `min_confidence`; `box_height`
    is the person's box height in normalised image units (the keypoint extent when the
    backend gives no box), a monotonic proxy for distance from a frontal camera.
    """
    if keypoints is None:
        return {"ankle_left": None, "ankle_right": None, "box_height": None}
    ankles: dict[str, tuple[float, float] | None] = {}
    for side in ("left", "right"):
        x, y, confidence = keypoints.joint(f"{side}_ankle")
        ankles[f"ankle_{side}"] = (x, y) if confidence >= min_confidence else None
    if keypoints.box is not None:
        height = keypoints.box[3] - keypoints.box[1]
    else:
        ys = [y for _, y, confidence in keypoints.joints if confidence >= min_confidence]
        height = (max(ys) - min(ys)) if len(ys) >= 2 else None
    return {**ankles, "box_height": height}


def _ankle_coordinates(sample: dict[str, Any], axis: str) -> list[float]:
    index = 0 if axis == "x" else 1
    return [
        float(sample[key][index])
        for key in ("ankle_left", "ankle_right")
        if sample.get(key) is not None
    ]


class _Line:
    """Crossing detection for one line: the first frame past it, confirmed past the band."""

    def __init__(self, course: Course, position: float):
        self.course = course
        self.position = position
        self.first_past_ms: float | None = None

    def reset(self) -> None:
        self.first_past_ms = None

    def observe(self, coordinates: list[float], t_ms: float) -> float | None:
        """The crossing time once any ankle is a band past the line, else `None`.

        An ankle back before the line cancels an unconfirmed crossing, so a foot that
        hovers on the line does not start the clock.
        """
        if not coordinates:
            return None
        furthest = max(self.course.past(self.position, c) for c in coordinates)
        if furthest <= 0:
            self.first_past_ms = None
            return None
        if self.first_past_ms is None:
            self.first_past_ms = t_ms
        if furthest > self.course.band:
            return self.first_past_ms
        return None

    def before(self, coordinates: list[float]) -> bool:
        """True when every visible ankle is at least a band before the line."""
        return bool(coordinates) and all(
            self.course.past(self.position, c) < -self.course.band for c in coordinates
        )


@dataclass
class _Trial:
    number: int
    walk_start_ms: float | None = None
    walk_end_ms: float | None = None
    box_height_start: float | None = None
    box_height_end: float | None = None
    trace: _RepTrace = field(default_factory=_RepTrace)


class GaitSpeedTimer(_Counter):
    """Four-metre gait speed: ready -> walking -> finished, for up to `trials` walks.

    `ready` needs every visible ankle before the start line for `ready_ms` (the standing
    start). `walking` begins at the first ankle crossing the start line (`walk_start`),
    `finished` at the first ankle crossing the finish line (`walk_end`, then a `trial`
    event with the elapsed time and speed). The person then returns behind the start
    line for the next trial. `summary()` selects the faster valid trial.
    """

    exercise = "gait"
    phases = ("ready", "walking", "finished")

    def __init__(
        self,
        session_id: str,
        thresholds: GaitThresholds | None = None,
        course: Course | None = None,
        exercise: str = "gait",
    ):
        self.thresholds = thresholds or GaitThresholds()
        super().__init__(session_id, self.thresholds.min_phase_ms)
        self.exercise = exercise
        self.course = course or Course()
        self.trials: list[dict[str, Any]] = []
        self._current: _Trial | None = None
        self._start_line = _Line(self.course, self.course.start)
        self._finish_line = _Line(self.course, self.course.finish)
        self._ready_since: float | None = None

    @property
    def complete(self) -> bool:
        return len(self.trials) >= self.thresholds.trials

    def _step(self, sample: dict[str, Any], t_ms: float) -> list[dict[str, Any]]:
        th = self.thresholds
        coordinates = _ankle_coordinates(sample, self.course.axis)
        gap = bool(sample.get("gap")) or not coordinates
        if self._current is not None and self.state == "walking":
            self._current.trace.observe(
                sample, th.min_core_confidence, None if gap else coordinates[0]
            )
        self._track_gap(gap, t_ms)
        if gap:
            return []
        events: list[dict[str, Any]] = []
        if self.state in ("idle", "finished"):
            if self._start_line.before(coordinates):
                self._ready_since = t_ms if self._ready_since is None else self._ready_since
                if t_ms - self._ready_since >= th.ready_ms and not (
                    self.state == "finished" and self.complete
                ):
                    self._start_line.reset()
                    self._finish_line.reset()
                    events.append(self._phase_event("ready", self._ready_since))
            else:
                self._ready_since = None
        elif self.state == "ready":
            crossed = self._start_line.observe(coordinates, t_ms)
            if crossed is not None:
                self._current = _Trial(len(self.trials) + 1, walk_start_ms=crossed)
                self._current.box_height_start = sample.get("box_height")
                self._current.trace = _RepTrace()
                self.trace = self._current.trace
                self._current.trace.observe(sample, th.min_core_confidence, coordinates[0])
                events.append(self._phase_event("walking", crossed))
                events.append(
                    {
                        "type": "walk_start",
                        "session_id": self.session_id,
                        "exercise": self.exercise,
                        "trial": self._current.number,
                        "t_ms": round(crossed),
                        "line": "start",
                        "source": SOURCE,
                    }
                )
        elif self.state == "walking" and self._current is not None:
            crossed = self._finish_line.observe(coordinates, t_ms)
            if crossed is not None:
                trial = self._current
                trial.walk_end_ms = crossed
                trial.box_height_end = sample.get("box_height")
                self._ready_since = None
                events.append(self._phase_event("finished", crossed))
                events.append(
                    {
                        "type": "walk_end",
                        "session_id": self.session_id,
                        "exercise": self.exercise,
                        "trial": trial.number,
                        "t_ms": round(crossed),
                        "line": "finish",
                        "elapsed_ms": round(crossed - (trial.walk_start_ms or crossed)),
                        "source": SOURCE,
                    }
                )
                events.append(self._trial_event(trial))
                self._current = None
                self.reps = len(self.trials)
        return events

    def _trial_event(self, trial: _Trial) -> dict[str, Any]:
        th = self.thresholds
        elapsed_ms = round((trial.walk_end_ms or 0) - (trial.walk_start_ms or 0))
        flags: list[str] = []
        quality = trial.trace.quality(th.gap_review_ms)
        if quality["status"] != "pass":
            flags.append(f"tracking_{quality['status']}")
        if self.course.axis == "y" and None not in (trial.box_height_start, trial.box_height_end):
            # Walking toward the camera the box grows; away from it the box shrinks.
            grew = trial.box_height_end > trial.box_height_start
            if grew != (self.course.direction > 0):
                flags.append("direction_unconfirmed")
                if quality["status"] == "pass":
                    quality["status"] = "review"
        status = "completed" if elapsed_ms > 0 and quality["status"] != "invalid" else "invalid"
        speed = self.course.metres / (elapsed_ms / 1000) if status == "completed" else None
        event = {
            "type": "trial",
            "session_id": self.session_id,
            "exercise": self.exercise,
            "trial": trial.number,
            "walk_start_ms": round(trial.walk_start_ms or 0),
            "walk_end_ms": round(trial.walk_end_ms or 0),
            "elapsed_ms": elapsed_ms,
            "elapsed_s": round(elapsed_ms / 1000, 3),
            "metres": self.course.metres,
            "speed_m_s": round(speed, 3) if speed is not None else None,
            "status": status,
            "quality": quality,
            "flags": flags,
            "cues": self._gap_cues(),
            "source": SOURCE,
        }
        self.trials.append(event)
        return event

    def _gap_cues(self) -> list[str]:
        gap_ms = self.trace.longest_gap_ms
        if gap_ms > self.thresholds.gap_review_ms:
            return [f"Tracking lost {gap_ms / 1000:.1f} s during the walk; timing uncertain."]
        return []

    def summary(self) -> dict[str, Any]:
        """Faster valid trial selected (protocol section 4), never the average."""
        th = self.thresholds
        valid = [t for t in self.trials if t["status"] == "completed" and t["speed_m_s"]]
        selected = max(valid, key=lambda t: t["speed_m_s"]) if valid else None
        speed = (
            self.course.metres / (selected["elapsed_ms"] / 1000) if selected is not None else None
        )
        flags = sorted({flag for t in self.trials for flag in t["flags"]})
        if len(valid) < th.trials:
            flags.append("incomplete" if not valid else "single_trial")
        if speed is not None and speed <= th.reference_speed_m_s:
            flags.append("below_reference")
        statuses = [t["quality"]["status"] for t in valid]
        if selected is None:
            quality = "invalid"
        elif "review" in statuses or len(valid) < th.trials:
            quality = "review"
        else:
            quality = "pass"
        return {
            "protocol": "gait-4m",
            "course": asdict(self.course),
            "trials": [dict(t) for t in self.trials],
            "valid_trials": len(valid),
            "complete": len(valid) >= th.trials,
            "selected_trial": selected["trial"] if selected else None,
            "selected_time_s": round(selected["elapsed_ms"] / 1000, 3) if selected else None,
            "selected_speed_m_s": round(speed, 3) if speed is not None else None,
            "selection_rule": "faster_valid_trial",
            "reference_speed_m_s": th.reference_speed_m_s,
            "reference_source": GAIT_REFERENCE_SOURCE,
            "below_reference": bool(speed is not None and speed <= th.reference_speed_m_s),
            "quality": quality,
            "flags": flags,
        }
