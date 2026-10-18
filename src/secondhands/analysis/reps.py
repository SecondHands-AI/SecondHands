"""Hysteresis state machines that count repetitions and emit contract `rep_event`s.

Both counters take one feature sample per frame (see `angles.features`) with a time in
milliseconds and return the events produced by that frame. Event dictionaries follow the
`rep_event` contract in the tech stack (`type`, `session_id`, `exercise`, `rep`, `phase`,
`duration_ms`, `depth_score`, `cues`, `source: "rules"`) and add the timing fields the
5xSTS scorer needs. The sit-to-stand counter also emits a `stand` event at each full
stand, because CS-30 and 5xSTS count stands and the 5xSTS clock stops at the fifth
stand, before the person sits back down. `shallow_attempt` events mark a rise that did
not reach the standing threshold. A `phase` event is emitted on every state change for
the live view.

The structure mirrors `decisions/triggers.py`: thresholds with hysteresis, a minimum phase
duration as a debounce, and timestamps taken at the first frame of the confirmed change
so timing stays within one frame of the crossing. Frames without a usable sample, or
with a value the session is holding across a short gap (`sample["gap"]`), never change
state, so a transition always has real samples on both sides of the threshold; a gap
longer than `gap_review_ms` inside a repetition marks it for review.
"""

from dataclasses import dataclass, field
from statistics import mean
from typing import Any

SOURCE = "rules"


@dataclass(frozen=True)
class SitToStandThresholds:
    """Leg-drop thresholds for a frontal chair stand; see `angles.leg_drop`.

    `seated_drop` and `standing_drop` apply to the signal the counter receives. The
    session normally calibrates the leg drop to a 0 (seated) to 1 (standing) range per
    person, in which case the defaults are fractions of that range (seated below 0.5,
    rising above 0.58, standing above 0.75, sitting below 0.67); the raw MediaPipe
    values from the live page were 0.55 and 0.85. A stand also needs the rise to have
    stopped (`max_rise_velocity`, signal units per second), so the stand time is the
    full stand and the first repetition does not end early while the range is still
    being learned.
    """

    seated_drop: float = 0.5
    standing_drop: float = 0.75
    hysteresis: float = 0.08
    max_rise_velocity: float = 0.3
    min_phase_ms: int = 100
    gap_review_ms: int = 1000
    rise_s: float = 2.0
    lean_deg: float = 35.0
    min_core_confidence: float = 0.5

    def __post_init__(self):
        if not 0 < self.seated_drop < self.standing_drop:
            raise ValueError("Require 0 < seated_drop < standing_drop")
        if self.hysteresis < 0 or self.min_phase_ms < 0 or self.rise_s <= 0:
            raise ValueError("Hysteresis and minimum phase must be nonnegative; rise_s positive")
        if self.max_rise_velocity <= 0:
            raise ValueError("max_rise_velocity must be positive")


@dataclass(frozen=True)
class SquatThresholds:
    """Knee-angle thresholds for a squat filmed from the side."""

    down_deg: float = 110.0
    up_deg: float = 160.0
    hysteresis_deg: float = 10.0
    min_phase_ms: int = 100
    gap_review_ms: int = 1000
    descent_s: float = 4.0
    lean_deg: float = 45.0
    min_core_confidence: float = 0.5

    def __post_init__(self):
        if not 0 < self.down_deg < self.up_deg <= 180:
            raise ValueError("Require 0 < down_deg < up_deg <= 180")


@dataclass
class _RepTrace:
    """What the current repetition has done so far."""

    rise_start_ms: float | None = None
    stand_ms: float | None = None
    sit_start_ms: float | None = None
    peak: float | None = None
    lean_peak: float = 0.0
    frames: int = 0
    good_frames: int = 0
    missing_frames: int = 0
    longest_gap_ms: float = 0.0
    confidences: list[float] = field(default_factory=list)

    def observe(self, sample: dict[str, Any], min_confidence: float, measure: float | None):
        self.frames += 1
        confidence = float(sample.get("core_confidence") or 0.0)
        self.confidences.append(confidence)
        if measure is None:
            self.missing_frames += 1
        elif confidence >= min_confidence:
            self.good_frames += 1
        lean = sample.get("trunk_lean")
        if lean is not None:
            self.lean_peak = max(self.lean_peak, float(lean))

    def quality(self, gap_review_ms: float) -> dict[str, Any]:
        """`pass` when the core joints were tracked throughout; `review` or `invalid` otherwise."""
        sampled = self.frames - self.missing_frames
        if self.frames == 0 or sampled == 0:
            return {"status": "invalid", "tracked_fraction": 0.0, "mean_confidence": 0.0}
        tracked = self.good_frames / sampled
        status = "pass" if tracked >= 0.9 else "review" if tracked >= 0.6 else "invalid"
        if status == "pass" and self.longest_gap_ms > gap_review_ms:
            status = "review"
        return {
            "status": status,
            "tracked_fraction": round(tracked, 3),
            "missing_frames": self.missing_frames,
            "longest_gap_ms": round(self.longest_gap_ms),
            "mean_confidence": round(mean(self.confidences), 3),
        }


class _Debounce:
    """Confirm a candidate state once it has been requested for `min_phase_ms`."""

    def __init__(self, min_phase_ms: int):
        self.min_phase_ms = min_phase_ms
        self.candidate: str | None = None
        self.since: float | None = None

    def confirm(self, wanted: str | None, t_ms: float) -> float | None:
        """Return the time the change first appeared once it is confirmed, else `None`."""
        if wanted is None:
            self.candidate = self.since = None
            return None
        if wanted != self.candidate:
            self.candidate, self.since = wanted, t_ms
        if t_ms - self.since >= self.min_phase_ms:
            since = self.since
            self.candidate = self.since = None
            return since
        return None


class _Counter:
    exercise = ""
    phases: tuple[str, ...] = ()

    def __init__(self, session_id: str, min_phase_ms: int):
        self.session_id = session_id
        self.state = "idle"
        self.reps = 0
        self.last_ms: float | None = None
        self.trace = _RepTrace()
        self._debounce = _Debounce(min_phase_ms)
        self._gap_start: float | None = None
        self.events: list[dict[str, Any]] = []

    def _phase_event(self, phase: str, t_ms: float) -> dict[str, Any]:
        self.state = phase
        return {
            "type": "phase",
            "session_id": self.session_id,
            "exercise": self.exercise,
            "phase": phase,
            "t_ms": round(t_ms),
            "rep": self.reps,
            "source": SOURCE,
        }

    def _shallow_event(self, t_ms: float, reached: float, target: float, unit: str):
        return {
            "type": "shallow_attempt",
            "session_id": self.session_id,
            "exercise": self.exercise,
            "rep": self.reps,
            "t_ms": round(t_ms),
            "reached": round(reached, 3),
            "target": target,
            "unit": unit,
            "cues": ["Not a full rep. All the way up, then down."],
            "source": SOURCE,
        }

    def _track_gap(self, gap: bool, t_ms: float) -> None:
        """Measure runs of frames without a usable sample; a gap never changes state."""
        if gap:
            if self._gap_start is None:
                self._gap_start = t_ms
            if self.state != "idle":
                self.trace.longest_gap_ms = max(self.trace.longest_gap_ms, t_ms - self._gap_start)
        elif self._gap_start is not None:
            if self.state != "idle":
                self.trace.longest_gap_ms = max(self.trace.longest_gap_ms, t_ms - self._gap_start)
            self._gap_start = None

    def _gap_cues(self) -> list[str]:
        gap_ms = self.trace.longest_gap_ms
        if gap_ms > self.thresholds.gap_review_ms:
            return [
                f"Tracking lost {gap_ms / 1000:.1f} s during rep {self.reps}; timing uncertain."
            ]
        return []

    def step(self, sample: dict[str, Any], t_ms: float) -> list[dict[str, Any]]:
        """Return the events for one frame. `sample["gap"]` marks a held or missing value."""
        if self.last_ms is not None and t_ms <= self.last_ms:
            return []
        self.last_ms = t_ms
        events = self._step(sample, t_ms)
        self.events.extend(events)
        return events

    def _step(self, sample: dict[str, Any], t_ms: float) -> list[dict[str, Any]]:
        raise NotImplementedError


class SitToStandCounter(_Counter):
    """Chair stand counter on the leg drop: seated -> rising -> standing -> sitting -> rep."""

    exercise = "chair_stand"
    phases = ("seated", "rising", "standing", "sitting")

    def __init__(
        self,
        session_id: str,
        thresholds: SitToStandThresholds | None = None,
        exercise: str = "chair_stand",
    ):
        self.thresholds = thresholds or SitToStandThresholds()
        super().__init__(session_id, self.thresholds.min_phase_ms)
        self.exercise = exercise
        self.stands = 0
        self._leave_ms: float | None = None
        self._previous: tuple[float, float] | None = None

    def _note_leaving(self, leaving: bool, t_ms: float) -> None:
        if not leaving:
            self._leave_ms = None
        elif self._leave_ms is None:
            self._leave_ms = t_ms

    def _wanted(self, drop: float, velocity: float) -> str | None:
        th = self.thresholds
        seated_now = drop < th.seated_drop and velocity > -th.max_rise_velocity
        standing_now = drop > th.standing_drop and velocity < th.max_rise_velocity
        if self.state == "idle":
            return "standing" if standing_now else "seated"
        if self.state == "seated" and drop > th.seated_drop + th.hysteresis:
            return "rising"
        if self.state == "rising":
            if standing_now:
                return "standing"
            if seated_now:
                return "seated"
        if self.state == "standing" and drop < th.standing_drop - th.hysteresis:
            return "sitting"
        if self.state == "sitting":
            if seated_now:
                return "seated"
            if standing_now:
                return "standing"
        return None

    def _step(self, sample: dict[str, Any], t_ms: float) -> list[dict[str, Any]]:
        th = self.thresholds
        drop = sample.get("leg_drop")
        gap = bool(sample.get("gap")) or drop is None
        if self.state != "idle":
            self.trace.observe(sample, th.min_core_confidence, None if gap else drop)
        self._track_gap(gap, t_ms)
        if gap:
            return []
        drop = float(drop)
        velocity = sample.get("leg_drop_velocity")
        if velocity is None:
            velocity = 0.0
            if self._previous is not None and t_ms > self._previous[0]:
                velocity = (drop - self._previous[1]) / ((t_ms - self._previous[0]) / 1000)
        self._previous = (t_ms, drop)
        if self.state in ("rising", "standing", "sitting"):
            self.trace.peak = drop if self.trace.peak is None else max(self.trace.peak, drop)
        # Seat-off and stand-leave times: the first frame past the resting threshold, so the
        # transition timers do not depend on the hysteresis band.
        if self.state == "seated":
            self._leave_ms = (
                (t_ms if self._leave_ms is None else self._leave_ms)
                if drop > th.seated_drop
                else None
            )
        elif self.state == "standing":
            self._leave_ms = (
                (t_ms if self._leave_ms is None else self._leave_ms)
                if drop < th.standing_drop
                else None
            )
        wanted = self._wanted(drop, float(velocity))
        since = self._debounce.confirm(wanted, t_ms)
        if since is None:
            return []
        events: list[dict[str, Any]] = []
        previous = self.state
        if previous == "idle":
            self.trace = _RepTrace()
            return [self._phase_event(wanted, since)]
        if wanted == "rising":
            self.trace = _RepTrace()
            self.trace.rise_start_ms = min(self._leave_ms or since, since)
            self.trace.peak = drop
            self.trace.observe(sample, th.min_core_confidence, drop)
        elif wanted == "standing" and previous == "rising":
            self.trace.stand_ms = since
            events.append(self._stand_event(since))
        elif wanted == "seated" and previous == "rising":
            events.append(
                self._shallow_event(since, self.trace.peak or drop, th.standing_drop, "leg_drop")
            )
        elif wanted == "sitting":
            self.trace.sit_start_ms = min(self._leave_ms or since, since)
        elif wanted == "seated" and previous == "sitting":
            events.append(self._finish_rep(since))
        self._leave_ms = None
        events.insert(0, self._phase_event(wanted, since))
        return events

    def _stand_event(self, stand_ms: float) -> dict[str, Any]:
        """A full stand: what CS-30 and 5xSTS count, emitted before the return to the seat."""
        th = self.thresholds
        self.stands += 1
        rise_start_ms = round(self.trace.rise_start_ms or stand_ms)
        rise_ms = round(stand_ms) - rise_start_ms
        return {
            "type": "stand",
            "session_id": self.session_id,
            "exercise": self.exercise,
            "rep": self.stands,
            "t_ms": round(stand_ms),
            "rise_start_ms": rise_start_ms,
            "rise_ms": rise_ms,
            "flags": ["slow_rise"] if rise_ms > th.rise_s * 1000 else [],
            "source": SOURCE,
        }

    def _finish_rep(self, seated_ms: float) -> dict[str, Any]:
        th = self.thresholds
        trace = self.trace
        self.reps += 1
        seated_ms = round(seated_ms)
        rise_start_ms = round(trace.rise_start_ms if trace.rise_start_ms is not None else seated_ms)
        stand_ms = round(trace.stand_ms if trace.stand_ms is not None else seated_ms)
        sit_start_ms = round(trace.sit_start_ms if trace.sit_start_ms is not None else stand_ms)
        rise_ms = stand_ms - rise_start_ms
        sit_ms = seated_ms - sit_start_ms
        duration_ms = seated_ms - rise_start_ms
        depth = min((trace.peak or 0.0) / th.standing_drop, 1.0)
        cues: list[str] = []
        flags: list[str] = []
        if rise_ms > th.rise_s * 1000:
            flags.append("slow_rise")
            cues.append("Try to stand up a little quicker.")
        if trace.lean_peak > th.lean_deg:
            flags.append("trunk_lean")
            cues.append("Keep your chest up as you rise.")
        cues += self._gap_cues()
        quality = trace.quality(th.gap_review_ms)
        if quality["status"] != "pass":
            flags.append(f"tracking_{quality['status']}")
        return {
            "type": "rep_event",
            "session_id": self.session_id,
            "exercise": self.exercise,
            "rep": self.reps,
            "phase": "seated",
            "duration_ms": duration_ms,
            "rise_ms": rise_ms,
            "sit_ms": sit_ms,
            "rise_start_ms": rise_start_ms,
            "stand_ms": stand_ms,
            "sit_start_ms": sit_start_ms,
            "seated_ms": seated_ms,
            "depth_score": round(depth, 3),
            "lean_peak_deg": round(trace.lean_peak, 1),
            "quality": quality,
            "flags": flags,
            "cues": cues,
            "source": SOURCE,
        }


class SquatCounter(_Counter):
    """Squat counter on the mean knee angle: standing -> down -> bottom -> up -> rep."""

    exercise = "squat"
    phases = ("standing", "down", "bottom", "up")

    def __init__(
        self, session_id: str, thresholds: SquatThresholds | None = None, exercise: str = "squat"
    ):
        self.thresholds = thresholds or SquatThresholds()
        super().__init__(session_id, self.thresholds.min_phase_ms)
        self.exercise = exercise
        self.min_knee: float | None = None

    def _wanted(self, knee: float) -> str | None:
        th = self.thresholds
        if self.state == "idle":
            return "bottom" if knee < th.down_deg else "standing"
        if self.state == "standing" and knee < th.up_deg - th.hysteresis_deg:
            return "down"
        if self.state == "down":
            if knee < th.down_deg:
                return "bottom"
            if knee > th.up_deg:
                return "standing"
        if self.state == "bottom" and knee > th.down_deg + th.hysteresis_deg:
            return "up"
        if self.state == "up":
            if knee > th.up_deg:
                return "standing"
            if knee < th.down_deg:
                return "bottom"
        return None

    def _step(self, sample: dict[str, Any], t_ms: float) -> list[dict[str, Any]]:
        th = self.thresholds
        knee = sample.get("knee")
        gap = bool(sample.get("gap")) or knee is None
        if self.state != "idle":
            self.trace.observe(sample, th.min_core_confidence, None if gap else knee)
        self._track_gap(gap, t_ms)
        if gap:
            return []
        knee = float(knee)
        if self.state in ("down", "bottom", "up"):
            self.min_knee = knee if self.min_knee is None else min(self.min_knee, knee)
        wanted = self._wanted(knee)
        since = self._debounce.confirm(wanted, t_ms)
        if since is None:
            return []
        events: list[dict[str, Any]] = []
        previous = self.state
        if previous == "idle":
            self.trace = _RepTrace()
            return [self._phase_event(wanted, since)]
        if wanted == "down":
            self.trace = _RepTrace()
            self.trace.rise_start_ms = since
            self.min_knee = knee
            self.trace.observe(sample, th.min_core_confidence, knee)
        elif wanted == "bottom" and previous == "down":
            self.trace.stand_ms = since
        elif wanted == "standing" and previous == "down":
            events.append(
                self._shallow_event(since, self.min_knee or knee, th.down_deg, "knee_deg")
            )
        elif wanted == "up":
            self.trace.sit_start_ms = since
        elif wanted == "standing" and previous == "up":
            events.append(self._finish_rep(since))
        events.insert(0, self._phase_event(wanted, since))
        return events

    def _finish_rep(self, up_ms: float) -> dict[str, Any]:
        th = self.thresholds
        trace = self.trace
        self.reps += 1
        up_ms = round(up_ms)
        start = round(trace.rise_start_ms if trace.rise_start_ms is not None else up_ms)
        descent_ms = round(trace.stand_ms if trace.stand_ms is not None else up_ms) - start
        depth = (th.up_deg - (self.min_knee or th.up_deg)) / (th.up_deg - th.down_deg)
        cues: list[str] = []
        flags: list[str] = []
        if depth < 1.0:
            cues.append("Go a little deeper.")
        if descent_ms > th.descent_s * 1000:
            flags.append("slow_descent")
        if trace.lean_peak > th.lean_deg:
            flags.append("trunk_lean")
            cues.append("Keep your chest up.")
        cues += self._gap_cues()
        quality = trace.quality(th.gap_review_ms)
        if quality["status"] != "pass":
            flags.append(f"tracking_{quality['status']}")
        return {
            "type": "rep_event",
            "session_id": self.session_id,
            "exercise": self.exercise,
            "rep": self.reps,
            "phase": "up",
            "duration_ms": up_ms - start,
            "descent_ms": descent_ms,
            "min_knee_deg": round(self.min_knee or th.up_deg, 1),
            "depth_score": round(min(max(depth, 0.0), 1.0), 3),
            "lean_peak_deg": round(trace.lean_peak, 1),
            "quality": quality,
            "flags": flags,
            "cues": cues,
            "source": SOURCE,
        }
