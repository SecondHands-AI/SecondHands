"""Two-minute step test counter on the COCO keypoints (marching in place, frontal camera).

Protocol: `Wiki/MotionVitals AI/Protocols/two-minute-step-test-protocol.md` and its output
specification. The rules implemented here, with the protocol lines they come from:

- Target height halfway between the kneecap and the iliac crest (protocol, "Setup"). The
  camera cannot see the iliac crest, so the target is the midpoint between the standing
  knee height and the model's hip joint, which sits lower than the crest: `target_lift`
  0.5 of the standing hip-to-knee drop. The protocol asks that this substitution be
  explicit, so the `calibration` event and the summary carry the reference values.
- Score = qualifying **right-knee** raises only, never doubled (scoring steps 2 and 5).
  Left raises are tracked for the alternating-form check (camera setup paragraph).
- One raise generates one event however many frames sit above the target (camera setup).
- The clock starts on "Go" (`start_ms` or `start()`; otherwise the first lift) and runs
  for `window_s` without pausing for rests or tracking gaps (scoring steps 1, 4, 5;
  outputs section 1). Raises after the window are reported but not counted.
- Rests are allowed and counted (`rest_ms` without a lift); a session that ends before
  the window is "stopped_early" with its partial count and elapsed time (safety section).

The lift signal per side is `1 - knee_drop / knee_drop_ref`, where `knee_drop` is the
knee below the hip midpoint in torso lengths (see `angles.leg_drop`, per side here) and
`knee_drop_ref` its median over the first `calibration_frames` standing frames; 0 is the
foot on the floor, 1 is the knee at hip height. `set_references()` fixes the references
from a calibration step instead. Hysteresis: a raise starts above `low_lift`, qualifies
above `target_lift`, and ends back below `low_lift`; each change needs `min_phase_ms`
(`_Debounce`). Gaps never change state; a gap longer than `gap_review_ms` inside a raise
marks it for review, as in `reps.py`.
"""

from dataclasses import dataclass, field
from math import hypot
from statistics import median
from typing import Any

from secondhands.perception.base import Keypoints

from .angles import DEFAULT_MIN_CONFIDENCE, MIN_TORSO_LENGTH, _mid, _points
from .reps import SOURCE, _Counter, _Debounce, _RepTrace

SIDES = ("right", "left")


def limb_features(
    keypoints: Keypoints | None, min_confidence: float = DEFAULT_MIN_CONFIDENCE
) -> dict[str, Any]:
    """Per-side leg positions in torso lengths, aspect-corrected, from a frontal camera.

    `knee_drop_<side>`: knee below the hip midpoint. `ankle_dx_<side>`: ankle to the
    side of its own hip (signed, image x). `ankle_y_<side>`: ankle below the hip
    midpoint. `ankle_sep`: distance between the ankles; `hip_width`: distance between
    the hip joints. Missing or low-confidence joints give `None`, never `NaN`.
    """
    out: dict[str, Any] = {"hip_width": None, "ankle_sep": None, "limb_confidence": 0.0}
    for side in SIDES:
        out[f"knee_drop_{side}"] = out[f"ankle_dx_{side}"] = out[f"ankle_y_{side}"] = None
    if keypoints is None:
        return out
    p = _points(keypoints, min_confidence)
    shoulders = _mid(p["left_shoulder"], p["right_shoulder"])
    hips = _mid(p["left_hip"], p["right_hip"])
    if shoulders is None or hips is None:
        return out
    torso = hypot(shoulders[0] - hips[0], shoulders[1] - hips[1])
    if torso < MIN_TORSO_LENGTH:
        return out
    names = ("left_shoulder", "right_shoulder", "left_hip", "right_hip")
    names += ("left_knee", "right_knee", "left_ankle", "right_ankle")
    out["limb_confidence"] = min(keypoints.joint(name)[2] for name in names)
    out["hip_width"] = abs(p["left_hip"][0] - p["right_hip"][0]) / torso
    for side in SIDES:
        knee, ankle, hip = p[f"{side}_knee"], p[f"{side}_ankle"], p[f"{side}_hip"]
        if knee is not None:
            out[f"knee_drop_{side}"] = (knee[1] - hips[1]) / torso
        if ankle is not None:
            out[f"ankle_dx_{side}"] = (ankle[0] - hip[0]) / torso
            out[f"ankle_y_{side}"] = (ankle[1] - hips[1]) / torso
    if p["left_ankle"] is not None and p["right_ankle"] is not None:
        out["ankle_sep"] = abs(p["left_ankle"][0] - p["right_ankle"][0]) / torso
    return out


@dataclass(frozen=True)
class StepTestThresholds:
    """Two-minute step test values; see the module docstring for the protocol lines.

    `target_lift` is the fraction of the standing hip-to-knee drop the knee must rise
    (0.5 = the midpoint, the protocol's target); `low_lift` is where a raise starts and
    ends, so the hysteresis band is `target_lift - low_lift`. `window_s` is the timed
    window; `rest_ms` without a lift inside it counts as a rest.
    """

    target_lift: float = 0.5
    low_lift: float = 0.15
    window_s: float = 120.0
    rest_ms: int = 3000
    min_phase_ms: int = 60
    gap_review_ms: int = 1000
    calibration_frames: int = 15
    calibration_tolerance: float = 0.25
    min_core_confidence: float = 0.5

    def __post_init__(self):
        if not 0 < self.low_lift < self.target_lift <= 1:
            raise ValueError("Require 0 < low_lift < target_lift <= 1")
        if self.window_s <= 0 or self.calibration_frames < 1:
            raise ValueError("window_s must be positive and calibration_frames at least 1")
        if self.min_phase_ms < 0 or self.rest_ms < 0:
            raise ValueError("min_phase_ms and rest_ms must be nonnegative")


@dataclass
class _SideTracker:
    """One knee: down -> lifting -> up -> down, with its own debounce and trace."""

    side: str
    debounce: _Debounce
    state: str = "down"
    lift_start_ms: float | None = None
    up_ms: float | None = None
    peak: float = 0.0
    count: int = 0
    trace: _RepTrace = field(default_factory=_RepTrace)


class StepTestCounter(_Counter):
    """Count qualifying right-knee raises for `window_s` from the start cue."""

    exercise = "step_test"
    phases = ("ready", "stepping", "resting", "done")

    def __init__(
        self,
        session_id: str,
        thresholds: StepTestThresholds | None = None,
        exercise: str = "step_test",
        start_ms: float | None = None,
    ):
        self.thresholds = thresholds or StepTestThresholds()
        super().__init__(session_id, self.thresholds.min_phase_ms)
        self.exercise = exercise
        self.start_ms = start_ms
        self.references: dict[str, float] | None = None
        self._calibration: dict[str, list[float]] = {side: [] for side in SIDES}
        self.sides = {
            side: _SideTracker(side, _Debounce(self.thresholds.min_phase_ms)) for side in SIDES
        }
        self.steps: list[dict[str, Any]] = []
        self.rests: list[tuple[float, float]] = []
        self.max_gap_ms = 0.0
        self._last_side: str | None = None
        self._last_down_ms: float | None = None
        self._resting_since: float | None = None
        self._done = False

    # Calibration -------------------------------------------------------------------

    def set_references(self, right_knee_drop: float, left_knee_drop: float) -> None:
        """Fix the standing knee drops (torso lengths) from a calibration step."""
        if right_knee_drop <= 0 or left_knee_drop <= 0:
            raise ValueError("Knee drop references must be positive")
        self.references = {"right": right_knee_drop, "left": left_knee_drop}

    def start(self, t_ms: float) -> None:
        """The "Go" cue: the two-minute clock runs from here."""
        self.start_ms = t_ms

    @property
    def end_ms(self) -> float | None:
        return None if self.start_ms is None else self.start_ms + self.thresholds.window_s * 1000

    def _calibrate(self, sample: dict[str, Any], t_ms: float) -> list[dict[str, Any]]:
        th = self.thresholds
        right, left = sample.get("knee_drop_right"), sample.get("knee_drop_left")
        if right is None or left is None or right <= 0 or left <= 0:
            return []
        if abs(right - left) > th.calibration_tolerance * max(right, left):
            return []  # one knee already up: not a standing frame
        self._calibration["right"].append(right)
        self._calibration["left"].append(left)
        if len(self._calibration["right"]) < th.calibration_frames:
            return []
        self.references = {side: median(values) for side, values in self._calibration.items()}
        return [
            {
                "type": "calibration",
                "session_id": self.session_id,
                "exercise": self.exercise,
                "t_ms": round(t_ms),
                "knee_drop_ref": {side: round(v, 3) for side, v in self.references.items()},
                "target_lift": th.target_lift,
                "target_definition": "midpoint between the standing knee and the hip joint",
                "source": SOURCE,
            },
            self._phase_event("ready", t_ms),
        ]

    # Frames --------------------------------------------------------------------------

    def _lift(self, sample: dict[str, Any], side: str) -> float | None:
        drop = sample.get(f"knee_drop_{side}")
        if drop is None or self.references is None:
            return None
        return 1 - float(drop) / self.references[side]

    def _step(self, sample: dict[str, Any], t_ms: float) -> list[dict[str, Any]]:
        th = self.thresholds
        lifts = {side: self._lift(sample, side) for side in SIDES}
        gap = bool(sample.get("gap")) or any(
            sample.get(f"knee_drop_{side}") is None for side in SIDES
        )
        confidence = float(sample.get("core_confidence") or 0.0)
        for tracker in self.sides.values():
            if tracker.state != "down":
                measure = None if gap else lifts[tracker.side]
                tracker.trace.observe(sample, th.min_core_confidence, measure)
        self._track_gap(gap, t_ms)
        if self._gap_start is not None:
            self.max_gap_ms = max(self.max_gap_ms, t_ms - self._gap_start)
            for tracker in self.sides.values():
                if tracker.state != "down":
                    tracker.trace.longest_gap_ms = max(
                        tracker.trace.longest_gap_ms, t_ms - self._gap_start
                    )
        events: list[dict[str, Any]] = []
        if self.references is None:
            if gap:
                return []
            return self._calibrate(sample, t_ms)
        if gap:
            return self._clock(t_ms)
        if self.state == "idle":
            events.append(self._phase_event("ready", t_ms))
        for side in SIDES:
            events += self._side(side, float(lifts[side]), confidence, t_ms)
        return events + self._clock(t_ms)

    def _side(self, side: str, lift: float, confidence: float, t_ms: float):
        th = self.thresholds
        tracker = self.sides[side]
        events: list[dict[str, Any]] = []
        if tracker.state == "down":
            if lift > th.low_lift:
                tracker.state = "lifting"
                tracker.lift_start_ms = t_ms
                tracker.peak = lift
                tracker.trace = _RepTrace()
                tracker.trace.observe({"core_confidence": confidence}, th.min_core_confidence, lift)
                tracker.debounce.confirm(None, t_ms)
                if self.start_ms is None:
                    self.start_ms = t_ms  # no cue given: the first lift starts the clock
                if self._resting_since is not None:
                    self.rests.append((self._resting_since, t_ms))
                    self._resting_since = None
                if self.state != "stepping":
                    events.append(self._phase_event("stepping", t_ms))
            return events
        tracker.peak = max(tracker.peak, lift)
        if tracker.state == "lifting":
            wanted = "up" if lift > th.target_lift else "down" if lift < th.low_lift else None
        else:  # up
            wanted = "down" if lift < th.low_lift else None
        since = tracker.debounce.confirm(wanted, t_ms)
        if since is None:
            return events
        if wanted == "up":
            tracker.state = "up"
            tracker.up_ms = since
            events.append(self._step_event(tracker, since))
        elif tracker.state == "lifting":
            tracker.state = "down"
            events.append(self._shallow_event(since, tracker.peak, th.target_lift, "knee_lift"))
            self._last_down_ms = since
        else:
            tracker.state = "down"
            events.append(self._finish_step(tracker, since))
            self._last_down_ms = since
        return events

    def _clock(self, t_ms: float) -> list[dict[str, Any]]:
        """Window end and rest detection on wall-clock time, gaps included."""
        th = self.thresholds
        events: list[dict[str, Any]] = []
        end = self.end_ms
        if end is not None and not self._done and t_ms >= end:
            self._done = True
            if self._resting_since is not None:
                self.rests.append((self._resting_since, end))
                self._resting_since = None
            events.append(self._phase_event("done", end))
            return events
        if self._done or self.start_ms is None:
            return events
        lifting = any(tracker.state != "down" for tracker in self.sides.values())
        last = self._last_down_ms if self._last_down_ms is not None else self.start_ms
        if not lifting and self._resting_since is None and t_ms - last > th.rest_ms:
            self._resting_since = last
            events.append(self._phase_event("resting", t_ms))
        return events

    # Events ---------------------------------------------------------------------------

    def _step_event(self, tracker: _SideTracker, up_ms: float) -> dict[str, Any]:
        """A qualifying raise: emitted when the knee reaches the target, like `stand`."""
        end = self.end_ms
        in_window = (
            self.start_ms is not None and up_ms >= self.start_ms and (end is None or up_ms <= end)
        )
        flags: list[str] = []
        if not in_window:
            flags.append("after_window" if end is not None and up_ms > end else "before_start")
        if tracker.side == "right" and self._last_side == "right":
            flags.append("no_alternation")
        counted = in_window and tracker.side == "right"
        tracker.count += 1
        if counted:
            self.reps += 1
        self._last_side = tracker.side
        lift_start_ms = round(tracker.lift_start_ms if tracker.lift_start_ms is not None else up_ms)
        event = {
            "type": "step",
            "session_id": self.session_id,
            "exercise": self.exercise,
            "rep": self.reps,
            "side": tracker.side,
            "side_count": tracker.count,
            "counted": counted,
            "t_ms": round(up_ms),
            "lift_start_ms": lift_start_ms,
            "rise_ms": round(up_ms) - lift_start_ms,
            "elapsed_ms": round(up_ms - self.start_ms) if self.start_ms is not None else None,
            "flags": flags,
            "source": SOURCE,
        }
        self.steps.append(event)
        return event

    def _finish_step(self, tracker: _SideTracker, down_ms: float) -> dict[str, Any]:
        th = self.thresholds
        trace = tracker.trace
        down_ms = round(down_ms)
        lift_start_ms = round(
            tracker.lift_start_ms if tracker.lift_start_ms is not None else down_ms
        )
        up_ms = round(tracker.up_ms if tracker.up_ms is not None else down_ms)
        step = self.steps[-1] if self.steps and self.steps[-1]["side"] == tracker.side else None
        flags = list(step["flags"]) if step else []
        cues: list[str] = []
        if tracker.peak < th.target_lift + 0.05:
            cues.append("Lift your knee a little higher.")
        if trace.longest_gap_ms > th.gap_review_ms:
            cues.append(
                f"Tracking lost {trace.longest_gap_ms / 1000:.1f} s during a step; "
                "timing uncertain."
            )
        quality = trace.quality(th.gap_review_ms)
        if quality["status"] != "pass":
            flags.append(f"tracking_{quality['status']}")
        return {
            "type": "rep_event",
            "session_id": self.session_id,
            "exercise": self.exercise,
            "rep": self.reps,
            "side": tracker.side,
            "side_count": tracker.count,
            "counted": bool(step and step["counted"]),
            "phase": "down",
            "duration_ms": down_ms - lift_start_ms,
            "rise_ms": up_ms - lift_start_ms,
            "lower_ms": down_ms - up_ms,
            "lift_start_ms": lift_start_ms,
            "up_ms": up_ms,
            "down_ms": down_ms,
            "peak_lift": round(tracker.peak, 3),
            "depth_score": round(min(tracker.peak / th.target_lift, 1.0), 3),
            "quality": quality,
            "flags": flags,
            "cues": cues,
            "source": SOURCE,
        }

    # Summary ----------------------------------------------------------------------------

    def summary_fields(self, last_ms: float | None = None) -> dict[str, Any]:
        """Session-level fields: the right count, cadence, rests, status, and gaps."""
        th = self.thresholds
        last_ms = self.last_ms if last_ms is None else last_ms
        counted = [s for s in self.steps if s["counted"]]
        left = [s for s in self.steps if s["side"] == "left" and "after_window" not in s["flags"]]
        if self.start_ms is None or last_ms is None:
            elapsed_ms = 0
        else:
            elapsed_ms = round(min(last_ms, self.end_ms) - self.start_ms)
        rests = list(self.rests)
        if self._resting_since is not None and last_ms is not None and not self._done:
            rests.append((self._resting_since, last_ms))
        if self.references is None or self.start_ms is None:
            status = "not_attempted"
        elif not self._done:
            status = "stopped_early"
        elif rests:
            status = "completed_with_rests"
        else:
            status = "completed"
        minutes = elapsed_ms / 60000
        flags = sorted({flag for step in self.steps for flag in step["flags"]})
        return {
            "steps": len(counted),
            "left_steps": len(left),
            "steps_per_minute": round(len(counted) / minutes, 1) if minutes > 0 else None,
            "cadence_definition": "qualifying right-knee raises per minute of elapsed window",
            "window_s": th.window_s,
            "start_ms": round(self.start_ms) if self.start_ms is not None else None,
            "end_ms": round(self.end_ms) if self.end_ms is not None else None,
            "elapsed_ms": elapsed_ms,
            "complete": self._done,
            "status": status,
            "rests": len(rests),
            "rest_ms": round(sum(b - a for a, b in rests)),
            "max_gap_ms": round(self.max_gap_ms),
            "knee_drop_ref": {k: round(v, 3) for k, v in self.references.items()}
            if self.references
            else None,
            "target_lift": th.target_lift,
            "flags": flags,
        }
