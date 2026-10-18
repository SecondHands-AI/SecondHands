"""Timed up and go on a calibrated course: `TugTimer`.

The clock follows the clinician's protocol (`timed-up-and-go-protocol.md`, section 4):
it starts at the spoken "Go" and stops when the buttocks contact the seat on return,
after stand -> walk -> turn -> return -> sit over a three-metre course. The camera
cannot hear the cue, so the operator presses a cue control when saying "Go"
(`TugTimer.cue(t_ms)`); without a cue the clock starts at the first movement
(seat-off) and the result is flagged `cue_missing`, because the output specification
(`timed-up-and-go-outputs.md`, section 1) requires the cue start, not first movement.
The 12-second reference is the CDC STEADI screening flag for older adults
(`BENCHMARKS_AND_EXAMPLE_DATA.md` section 2): 12.0 s or longer triggers it.

Phases: `seated` -> `rising` -> `walking_out` -> `turn` -> `walking_back` -> `sitting`
-> `seated`. The stand and the final sit come from a `SitToStandCounter` on the leg
drop, instantiated here and fed the same calibrated sample the chair-stand protocols
use. `walking_out` begins at the full stand; the ankles crossing the course start line
away from the chair and the three-metre marker are recorded as `line_cross` events.
The turn is the direction reversal of the ankles along the course axis: the phase
starts when the outward progress stops (the furthest point reached) and ends once the
ankles have come back by `turn_band`. In the frontal view the body box shrinks on the
way out and grows on the way back, which is checked at the turn. Tracking gaps never
change state; a gap longer than `gap_review_ms` marks the attempt for review, and a
sit without a detected turn is flagged rather than reported as a clean completion.
"""

from dataclasses import asdict, dataclass
from typing import Any

from .gait import Course, _ankle_coordinates
from .reps import SOURCE, SitToStandCounter, SitToStandThresholds, _Counter, _RepTrace

TUG_REFERENCE_S = 12.0
TUG_REFERENCE_SOURCE = (
    "CDC STEADI TUG: 12 seconds or longer is the fall-risk screening flag for older "
    "adults; see BENCHMARKS_AND_EXAMPLE_DATA.md section 2"
)
PHASE_ORDER = ("rising", "walking_out", "turn", "walking_back", "sitting")


@dataclass(frozen=True)
class TugThresholds:
    """Timing parameters for the timed up and go; the course lines live on the protocol.

    The chair-stand thresholds (`sit_to_stand`) drive the inner `SitToStandCounter`.
    `turn_band` is how far (normalised image units along the course axis) the ankles
    must come back from their furthest point before the return walk is confirmed.
    """

    sit_to_stand: SitToStandThresholds = SitToStandThresholds()
    min_phase_ms: int = 100
    gap_review_ms: int = 1000
    turn_band: float = 0.05
    reference_s: float = TUG_REFERENCE_S

    def __post_init__(self):
        if self.min_phase_ms < 0 or self.gap_review_ms < 0:
            raise ValueError("Durations must be nonnegative")
        if self.turn_band <= 0 or self.reference_s <= 0:
            raise ValueError("turn_band and reference_s must be positive")

    def flat(self) -> dict[str, Any]:
        """The numeric fields a threshold editor can set, inner chair-stand ones included."""
        return {
            **asdict(self.sit_to_stand),
            **{k: v for k, v in asdict(self).items() if k != "sit_to_stand"},
        }

    def with_overrides(self, overrides: dict[str, Any]) -> "TugThresholds":
        inner = {k: v for k, v in overrides.items() if k in asdict(self.sit_to_stand)}
        outer = {k: v for k, v in overrides.items() if k not in inner}
        return TugThresholds(
            sit_to_stand=SitToStandThresholds(**{**asdict(self.sit_to_stand), **inner}),
            **{**{k: v for k, v in asdict(self).items() if k != "sit_to_stand"}, **outer},
        )


class TugTimer(_Counter):
    """One timed up and go: cue or seat-off to the return to the seat, with phase times."""

    exercise = "tug"
    phases = ("seated", "rising", "walking_out", "turn", "walking_back", "sitting")

    def __init__(
        self,
        session_id: str,
        thresholds: TugThresholds | None = None,
        course: Course | None = None,
        exercise: str = "tug",
    ):
        self.thresholds = thresholds or TugThresholds()
        super().__init__(session_id, self.thresholds.min_phase_ms)
        self.exercise = exercise
        self.course = course or Course(metres=3.0)
        self.inner = SitToStandCounter(session_id, self.thresholds.sit_to_stand, "chair_stand")
        self.cue_ms: float | None = None
        self.phase_ms: dict[str, float] = {}
        self.seated_ms: float | None = None
        self.result: dict[str, Any] | None = None
        self.line_crossings: list[dict[str, Any]] = []
        self._far: tuple[float, float] | None = None  # (coordinate past start, t_ms)
        self._box_out: float | None = None
        self._box_turn: float | None = None
        self._out_crossed: dict[str, bool] = {"start": False, "marker": False}
        self._back_crossed: dict[str, bool] = {"marker": False, "start": False}

    def cue(self, t_ms: float) -> dict[str, Any]:
        """The operator's "Go": starts the clock when it precedes the first movement."""
        if self.cue_ms is None and self.result is None:
            self.cue_ms = t_ms
        event = {
            "type": "cue",
            "session_id": self.session_id,
            "exercise": self.exercise,
            "t_ms": round(t_ms),
            "accepted": self.cue_ms == t_ms,
            "source": SOURCE,
        }
        self.events.append(event)
        return event

    def _line_cross(self, line: str, direction: str, t_ms: float) -> dict[str, Any]:
        event = {
            "type": "line_cross",
            "session_id": self.session_id,
            "exercise": self.exercise,
            "line": line,
            "direction": direction,
            "t_ms": round(t_ms),
            "source": SOURCE,
        }
        self.line_crossings.append(event)
        return event

    def _enter(self, phase: str, t_ms: float) -> dict[str, Any]:
        self.phase_ms.setdefault(phase, t_ms)
        return self._phase_event(phase, t_ms)

    def _step(self, sample: dict[str, Any], t_ms: float) -> list[dict[str, Any]]:
        th = self.thresholds
        coordinates = _ankle_coordinates(sample, self.course.axis)
        drop = sample.get("leg_drop")
        gap = bool(sample.get("gap")) or drop is None
        if self.state != "idle" and self.result is None:
            self.trace.observe(sample, th.sit_to_stand.min_core_confidence, None if gap else drop)
        self._track_gap(gap, t_ms)
        inner_events = self.inner.step(sample, t_ms)
        if self.result is not None:
            return []
        events: list[dict[str, Any]] = []
        for event in inner_events:
            events += self._on_inner(event, sample, t_ms)
        if coordinates and not gap and self.state in ("walking_out", "turn", "walking_back"):
            events += self._on_walk(coordinates, sample.get("box_height"), t_ms)
        return events

    def _on_inner(self, event: dict[str, Any], sample: dict[str, Any], t_ms: float) -> list:
        kind = event["type"]
        if kind == "phase":
            phase = event["phase"]
            if phase == "seated" and self.state in ("idle", "standing"):
                self.trace = _RepTrace()
                return [self._enter("seated", event["t_ms"])]
            if phase == "standing" and self.state == "idle":
                return [self._phase_event("standing", event["t_ms"])]
            if phase == "rising" and self.state in ("seated", "idle"):
                return [self._enter("rising", event["t_ms"])]
            if phase == "sitting" and self.state in ("walking_out", "turn", "walking_back"):
                sit_ms = self.inner.trace.sit_start_ms or event["t_ms"]
                return [self._enter("sitting", sit_ms)]
            return []
        if kind == "stand":
            events = [dict(event)]
            if self.state == "rising":
                self.phase_ms["rising"] = min(
                    self.phase_ms.get("rising", t_ms), event["rise_start_ms"]
                )
                self._far = None
                self._box_out = sample.get("box_height")
                events.append(self._enter("walking_out", event["t_ms"]))
            return events
        if kind == "rep_event" and self.state == "sitting":
            return self._finish(event)
        if kind == "shallow_attempt":
            return [dict(event)]
        return []

    def _on_walk(self, coordinates: list[float], box_height: float | None, t_ms: float) -> list:
        course = self.course
        progress = max(course.past(course.start, c) for c in coordinates)
        events: list[dict[str, Any]] = []
        if self.state == "walking_out":
            for name, line in (("start", course.start), ("marker", course.finish)):
                if not self._out_crossed[name] and any(
                    course.past(line, c) > course.band for c in coordinates
                ):
                    self._out_crossed[name] = True
                    events.append(self._line_cross(name, "out", t_ms))
            if self._far is None or progress > self._far[0]:
                self._far = (progress, t_ms)
            elif self._far[0] - progress > course.band:
                self._box_turn = box_height
                events.append(self._enter("turn", self._far[1]))
        elif self.state == "turn":
            if self._far is not None and self._far[0] - progress > self.thresholds.turn_band:
                events.append(self._enter("walking_back", t_ms))
            elif self._far is not None and progress > self._far[0]:
                self._far = (progress, t_ms)
        if self.state == "walking_back":
            for name, line in (("marker", course.finish), ("start", course.start)):
                if not self._back_crossed[name] and all(
                    course.past(line, c) < -course.band for c in coordinates
                ):
                    self._back_crossed[name] = True
                    events.append(self._line_cross(name, "back", t_ms))
        return events

    def _finish(self, rep: dict[str, Any]) -> list[dict[str, Any]]:
        """Seat contact on return ends the clock: the `seated` phase and the `tug_result`."""
        th = self.thresholds
        seated_ms = float(rep["seated_ms"])
        self.seated_ms = seated_ms
        self.phase_ms.setdefault("sitting", float(rep["sit_start_ms"]))
        self.phase_ms.setdefault("rising", float(rep["rise_start_ms"]))
        first_movement = self.phase_ms["rising"]
        start_ms = (
            self.cue_ms if self.cue_ms is not None and self.cue_ms <= first_movement else None
        )
        flags: list[str] = []
        if start_ms is None:
            start_ms = first_movement
            flags.append("cue_missing")
        total_ms = round(seated_ms - start_ms)
        if "turn" not in self.phase_ms:
            flags.append("turn_not_detected")
        if "turn" in self.phase_ms and not self._out_crossed["marker"]:
            flags.append("turn_before_marker")
        if (
            self.course.axis == "y"
            and self._box_out is not None
            and self._box_turn is not None
            and not (self._box_turn < self._box_out) == (self.course.direction < 0)
        ):
            flags.append("direction_unconfirmed")
        quality = self.trace.quality(th.gap_review_ms)
        if quality["status"] != "pass":
            flags.append(f"tracking_{quality['status']}")
        for flag in rep.get("flags", []):
            if flag.startswith("tracking_") and flag not in flags:
                flags.append(flag)
        status = "pass" if quality["status"] == "pass" else quality["status"]
        if status == "pass" and ("turn_not_detected" in flags or "direction_unconfirmed" in flags):
            status = "review"
        phases = self._phase_durations(seated_ms)
        self.result = {
            "type": "tug_result",
            "session_id": self.session_id,
            "exercise": self.exercise,
            "start_ms": round(start_ms),
            "start_rule": "cue" if "cue_missing" not in flags else "first_movement",
            "cue_ms": round(self.cue_ms) if self.cue_ms is not None else None,
            "first_movement_ms": round(first_movement),
            "seated_ms": round(seated_ms),
            "total_ms": total_ms,
            "total_s": round(total_ms / 1000, 2),
            "phases": phases,
            "line_crossings": [dict(e) for e in self.line_crossings],
            "quality": {**quality, "status": status},
            "flags": flags,
            "cues": self._gap_cues(),
            "source": SOURCE,
        }
        self.reps = 1
        return [self._phase_event("seated", seated_ms), self.result]

    def _phase_durations(self, seated_ms: float) -> dict[str, int | None]:
        order = [p for p in PHASE_ORDER if p in self.phase_ms]
        durations: dict[str, int | None] = {p: None for p in PHASE_ORDER}
        for index, phase in enumerate(order):
            end = self.phase_ms[order[index + 1]] if index + 1 < len(order) else seated_ms
            durations[phase] = round(end - self.phase_ms[phase])
        return durations

    def _gap_cues(self) -> list[str]:
        gap_ms = self.trace.longest_gap_ms
        if gap_ms > self.thresholds.gap_review_ms:
            return [f"Tracking lost {gap_ms / 1000:.1f} s during the test; timing uncertain."]
        return []

    def summary(self) -> dict[str, Any]:
        th = self.thresholds
        result = self.result
        total_s = result["total_s"] if result else None
        flags = list(result["flags"]) if result else ["incomplete"]
        if total_s is not None and total_s >= th.reference_s:
            flags.append("above_reference")
        return {
            "protocol": "tug",
            "course": asdict(self.course),
            "complete": result is not None,
            "total_s": total_s,
            "start_rule": result["start_rule"] if result else None,
            "cue_ms": round(self.cue_ms) if self.cue_ms is not None else None,
            "start_ms": result["start_ms"] if result else None,
            "seated_ms": result["seated_ms"] if result else None,
            "phases": result["phases"] if result else self._phase_durations(self.last_ms or 0),
            "phase_start_ms": {k: round(v) for k, v in self.phase_ms.items()},
            "line_crossings": [dict(e) for e in self.line_crossings],
            "reference_s": th.reference_s,
            "reference_source": TUG_REFERENCE_SOURCE,
            "above_reference": bool(total_s is not None and total_s >= th.reference_s),
            "quality": result["quality"]["status"] if result else "invalid",
            "flags": flags,
        }
