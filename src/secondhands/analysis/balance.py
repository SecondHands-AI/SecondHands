"""Timed balance holds on the COCO keypoints from a frontal camera.

Three variants, each a `BalanceHoldTimer`:

- `side-by-side`: feet together, hold up to 10 s. The SPPB balance item named in
  `Wiki/MotionVitals AI/clinical-performance-library.md` (SPPB rows); no protocol file
  of its own exists yet (`BENCHMARKS_AND_EXAMPLE_DATA.md`, "Scope and evidence limits").
- `forward-knee-lift`: `Protocols/custom-forward-knee-lift-balance.md`. Right knee first,
  then left, 5 s each ("Assessor procedure" 2 to 6). Timing starts at foot-off (step 2;
  outputs section 1), ends at five seconds or at the first terminating event: lifted
  foot touches down, stance foot hops or steps, support, assistance, or a request to
  stop (step 4). No lift height is prescribed (setup, last bullet), so `knee_lift` is a
  low floor-clearance threshold, not a target. A 4.9 s hold is not rounded up (outputs).
- `side-leg-lift`: `Protocols/custom-side-leg-lift-balance.md`. Same timing and ending
  rules (procedure 2 to 4); a low sideways lift measured as the ankle's lateral
  displacement from its feet-together position, with no angle cutoff (setup; outputs).

Support, assistance, and a request to stop cannot be seen in the pose, so the timer
reports `foot_down`, `step`, `target`, and `session_end`; support use stays a manual
field, as the protocols ask ("Record ... separately"). Each side keeps its first attempt
(the protocols say not to replace it with a better one); later holds on the same side
are reported with a higher `attempt` number and do not change the per-side result.

Events: `hold_start` (side, attempt, `t_ms` at foot-off), `hold_end` (`held_ms` capped at
the target, `reason`, `target_reached`, quality), `foot_down` when a foot lowers after
the target was reached (the actual foot-down time kept separately, as the outputs ask),
and `phase` on every state change. Phases carry the side the person should lift next
(`ready_right`, `holding_right`, `recover_right`, `ready_left`, ...), so the Home view
can read its instruction from the phase alone; `side-by-side` uses `ready`, `holding`,
`done`. Gaps never change state; one longer than `gap_review_ms` inside a hold marks it
for review, as in `reps.py`.
"""

from dataclasses import dataclass
from statistics import median
from typing import Any

from .reps import SOURCE, _Counter, _RepTrace
from .steps import SIDES

VARIANTS = ("side-by-side", "forward-knee-lift", "side-leg-lift")


@dataclass(frozen=True)
class BalanceThresholds:
    """Hold target and pose tolerances; the protocol lines are in the module docstring.

    `target_s`: the capped hold (10 s side-by-side, 5 s per side for the custom tasks).
    `feet_together_ratio`: ankle separation at or below this multiple of the hip-joint
    width counts as feet together. `step_tolerance`: an ankle moving further than this
    (torso lengths) from where it was at foot-off is a step or hop. `knee_lift`: lift
    fraction of the standing hip-to-knee drop that counts as the foot off the floor;
    `side_lift`: lateral ankle displacement (torso lengths) from its calibrated resting
    position that counts as a sideways lift. Both have a hysteresis band for the return.
    """

    target_s: float = 5.0
    feet_together_ratio: float = 1.2
    step_tolerance: float = 0.3
    knee_lift: float = 0.2
    side_lift: float = 0.3
    hysteresis: float = 0.08
    min_phase_ms: int = 100
    gap_review_ms: int = 1000
    calibration_frames: int = 15
    min_core_confidence: float = 0.5

    def __post_init__(self):
        if self.target_s <= 0 or self.step_tolerance <= 0 or self.feet_together_ratio <= 0:
            raise ValueError("target_s, step_tolerance, and feet_together_ratio must be positive")
        if self.knee_lift <= self.hysteresis or self.side_lift <= self.hysteresis:
            raise ValueError("Lift thresholds must exceed the hysteresis band")
        if self.min_phase_ms < 0 or self.calibration_frames < 1:
            raise ValueError("min_phase_ms must be nonnegative; calibration_frames at least 1")


@dataclass
class _Hold:
    side: str
    attempt: int
    start_ms: float
    anchors: dict[str, tuple[float, float]]
    trace: _RepTrace
    target_reached: bool = False
    end_ms: float | None = None


class BalanceHoldTimer(_Counter):
    """Time one hold (side-by-side) or one hold per side (custom tasks)."""

    exercise = "balance"
    phases = ("ready", "holding", "recover", "done")

    def __init__(
        self,
        session_id: str,
        thresholds: BalanceThresholds | None = None,
        exercise: str = "balance",
        variant: str = "side-by-side",
    ):
        if variant not in VARIANTS:
            raise ValueError(f"Unknown balance variant {variant!r}; choose one of {VARIANTS}")
        self.thresholds = thresholds or BalanceThresholds()
        super().__init__(session_id, self.thresholds.min_phase_ms)
        self.exercise = exercise
        self.variant = variant
        self.sides: tuple[str, ...] = ("both",) if variant == "side-by-side" else SIDES
        self.references: dict[str, float] | None = None
        self._calibration: dict[str, list[float]] = {}
        self.holds: list[dict[str, Any]] = []
        self.first: dict[str, dict[str, Any]] = {}
        self.attempts: dict[str, int] = dict.fromkeys(self.sides, 0)
        self.current: _Hold | None = None
        self.max_gap_ms = 0.0
        self._done = False

    # Calibration ------------------------------------------------------------------------

    def set_references(self, **references: float) -> None:
        """Fix the standing references: `knee_drop_right/left` and `ankle_dx_right/left`."""
        self.references = {key: float(value) for key, value in references.items()}

    def _calibrate(self, sample: dict[str, Any], t_ms: float) -> list[dict[str, Any]]:
        keys = [f"knee_drop_{s}" for s in SIDES] + [f"ankle_dx_{s}" for s in SIDES]
        values = {key: sample.get(key) for key in keys}
        if any(value is None for value in values.values()):
            return []
        if values["knee_drop_right"] <= 0 or values["knee_drop_left"] <= 0:
            return []
        for key, value in values.items():
            self._calibration.setdefault(key, []).append(float(value))
        if len(self._calibration["knee_drop_right"]) < self.thresholds.calibration_frames:
            return []
        self.references = {key: median(vals) for key, vals in self._calibration.items()}
        return [
            {
                "type": "calibration",
                "session_id": self.session_id,
                "exercise": self.exercise,
                "variant": self.variant,
                "t_ms": round(t_ms),
                "references": {k: round(v, 3) for k, v in self.references.items()},
                "source": SOURCE,
            },
            self._phase_event(self._ready_phase(), t_ms),
        ]

    # Pose conditions --------------------------------------------------------------------

    def pending_side(self) -> str | None:
        """The side whose first attempt is still missing, right before left."""
        return next((side for side in self.sides if side not in self.first), None)

    def _ready_phase(self) -> str:
        side = self.pending_side()
        if side is None:
            return "done"
        return "ready" if side == "both" else f"ready_{side}"

    def _phase_name(self, base: str, side: str) -> str:
        return base if side == "both" else f"{base}_{side}"

    def _lift(self, sample: dict[str, Any], side: str) -> float | None:
        """How far the side's foot is off the floor, on the variant's own signal."""
        if self.references is None:
            return None
        if self.variant == "forward-knee-lift":
            drop = sample.get(f"knee_drop_{side}")
            return None if drop is None else 1 - float(drop) / self.references[f"knee_drop_{side}"]
        dx = sample.get(f"ankle_dx_{side}")
        return None if dx is None else abs(float(dx) - self.references[f"ankle_dx_{side}"])

    def _lift_threshold(self) -> float:
        th = self.thresholds
        return th.knee_lift if self.variant == "forward-knee-lift" else th.side_lift

    def _feet_together(self, sample: dict[str, Any]) -> bool | None:
        sep, width = sample.get("ankle_sep"), sample.get("hip_width")
        if sep is None or width is None:
            return None
        return float(sep) <= self.thresholds.feet_together_ratio * max(float(width), 1e-6)

    def _lifted_side(self, sample: dict[str, Any], margin: float = 0.0) -> str | None:
        """The side lifted above the threshold (plus `margin`), the higher one if both."""
        best, best_lift = None, self._lift_threshold() + margin
        for side in SIDES:
            lift = self._lift(sample, side)
            if lift is not None and lift > best_lift:
                best, best_lift = side, lift
        return best

    @staticmethod
    def _anchors(sample: dict[str, Any]) -> dict[str, tuple[float, float]]:
        out = {}
        for side in SIDES:
            dx, y = sample.get(f"ankle_dx_{side}"), sample.get(f"ankle_y_{side}")
            if dx is not None and y is not None:
                out[side] = (float(dx), float(y))
        return out

    def _stepped(self, sample: dict[str, Any], hold: _Hold) -> bool:
        """An anchored ankle moved further than `step_tolerance` since foot-off."""
        stance = SIDES if hold.side == "both" else tuple(s for s in SIDES if s != hold.side)
        now = self._anchors(sample)
        for side in stance:
            if side in hold.anchors and side in now:
                (ax, ay), (bx, by) = hold.anchors[side], now[side]
                if max(abs(ax - bx), abs(ay - by)) > self.thresholds.step_tolerance:
                    return True
        if hold.side == "both" and self._feet_together(sample) is False:
            return True
        return False

    # Frames -------------------------------------------------------------------------------

    def _step(self, sample: dict[str, Any], t_ms: float) -> list[dict[str, Any]]:
        th = self.thresholds
        needed = [sample.get(f"ankle_dx_{s}") for s in SIDES]
        if self.variant == "forward-knee-lift":
            needed += [sample.get(f"knee_drop_{s}") for s in SIDES]
        gap = bool(sample.get("gap")) or any(value is None for value in needed)
        if self.current is not None:
            self.current.trace.observe(sample, th.min_core_confidence, None if gap else 1.0)
        self._track_gap(gap, t_ms)
        if self._gap_start is not None:
            self.max_gap_ms = max(self.max_gap_ms, t_ms - self._gap_start)
            if self.current is not None:
                self.current.trace.longest_gap_ms = max(
                    self.current.trace.longest_gap_ms, t_ms - self._gap_start
                )
        if self.references is None:
            return [] if gap else self._calibrate(sample, t_ms)
        events: list[dict[str, Any]] = []
        hold = self.current
        # The target is wall-clock time, so it is reached on a gap frame too.
        if (
            hold is not None
            and not hold.target_reached
            and t_ms - hold.start_ms >= th.target_s * 1000
        ):
            hold.target_reached = True
            end_ms = hold.start_ms + th.target_s * 1000
            events.append(self._end_hold(hold, end_ms, "target"))
            phase = "done" if self._done else self._phase_name("recover", hold.side)
            events.insert(0, self._phase_event(phase, end_ms))
        if gap:
            return events
        if self.state == "idle":
            events.append(self._phase_event(self._ready_phase(), t_ms))
        if self._done:
            return events
        wanted = self._wanted(sample, t_ms)
        since = self._debounce.confirm(wanted, t_ms)
        if since is None:
            return events
        events += self._transition(wanted, sample, since, t_ms)
        return events

    def _wanted(self, sample: dict[str, Any], t_ms: float) -> str | None:
        hold = self.current
        if hold is None:
            if self.state.startswith("recover"):
                lifted = self._lifted_side(sample, -self.thresholds.hysteresis)
                return None if lifted else "ready"
            if self.variant == "side-by-side":
                return "hold:both" if self._feet_together(sample) else None
            lifted = self._lifted_side(sample)
            return f"hold:{lifted}" if lifted else None
        if hold.target_reached:
            # Waiting for the foot to come down after the capped hold.
            lifted = self._lifted_side(sample, -self.thresholds.hysteresis)
            return None if lifted == hold.side else "foot_down"
        if self._stepped(sample, hold):
            return "end:step"
        if hold.side != "both":
            lift = self._lift(sample, hold.side)
            if lift is not None and lift < self._lift_threshold() - self.thresholds.hysteresis:
                return "end:foot_down"
        return None

    def _transition(self, wanted: str, sample: dict[str, Any], since: float, t_ms: float):
        events: list[dict[str, Any]] = []
        hold = self.current
        if wanted.startswith("hold:"):
            side = wanted.split(":", 1)[1]
            self.attempts[side] += 1
            trace = _RepTrace()
            trace.observe(sample, self.thresholds.min_core_confidence, 1.0)
            self.current = _Hold(side, self.attempts[side], since, self._anchors(sample), trace)
            events.append(self._phase_event(self._phase_name("holding", side), since))
            events.append(
                {
                    "type": "hold_start",
                    "session_id": self.session_id,
                    "exercise": self.exercise,
                    "variant": self.variant,
                    "side": side,
                    "stance_side": self._stance(side),
                    "attempt": self.attempts[side],
                    "t_ms": round(since),
                    "target_ms": round(self.thresholds.target_s * 1000),
                    "flags": ["order"] if side != "both" and side != self.pending_side() else [],
                    "source": SOURCE,
                }
            )
        elif wanted.startswith("end:") and hold is not None:
            reason = wanted.split(":", 1)[1]
            events.append(self._phase_event(self._phase_name("recover", hold.side), since))
            events.append(self._end_hold(hold, since, reason))
        elif wanted == "foot_down" and hold is not None:
            events.append(
                {
                    "type": "foot_down",
                    "session_id": self.session_id,
                    "exercise": self.exercise,
                    "side": hold.side,
                    "attempt": hold.attempt,
                    "t_ms": round(since),
                    "hold_start_ms": round(hold.start_ms),
                    "actual_hold_ms": round(since - hold.start_ms),
                    "source": SOURCE,
                }
            )
            self.current = None
            events.append(self._phase_event(self._ready_phase(), since))
            self._done = self.pending_side() is None
        elif wanted == "ready":
            events.append(self._phase_event(self._ready_phase(), since))
            self._done = self.pending_side() is None
        return events

    @staticmethod
    def _stance(side: str) -> str:
        return "both" if side == "both" else ("left" if side == "right" else "right")

    def _end_hold(self, hold: _Hold, end_ms: float, reason: str) -> dict[str, Any]:
        th = self.thresholds
        held_ms = min(end_ms - hold.start_ms, th.target_s * 1000)
        hold.end_ms = end_ms
        quality = hold.trace.quality(th.gap_review_ms)
        flags: list[str] = []
        if quality["status"] != "pass":
            flags.append(f"tracking_{quality['status']}")
        if reason != "target":
            flags.append(reason)
        cues: list[str] = []
        if reason == "step":
            cues.append("Keep your standing foot still.")
        elif reason == "foot_down":
            cues.append("Try to keep your foot up a little longer.")
        if hold.trace.longest_gap_ms > th.gap_review_ms:
            cues.append(
                f"Tracking lost {hold.trace.longest_gap_ms / 1000:.1f} s during the hold; "
                "timing uncertain."
            )
        event = {
            "type": "hold_end",
            "session_id": self.session_id,
            "exercise": self.exercise,
            "variant": self.variant,
            "side": hold.side,
            "stance_side": self._stance(hold.side),
            "attempt": hold.attempt,
            "rep": self.reps + 1,
            "t_ms": round(end_ms),
            "start_ms": round(hold.start_ms),
            "held_ms": round(held_ms),
            "target_ms": round(th.target_s * 1000),
            "target_reached": reason == "target",
            "reason": reason,
            "status": "completed" if reason == "target" else "ended_early",
            "quality": quality,
            "flags": flags,
            "cues": cues,
            "source": SOURCE,
        }
        self.holds.append(event)
        self.reps += 1
        if hold.side not in self.first:
            self.first[hold.side] = event
        if reason != "target":
            self.current = None
            if self.variant == "side-by-side":
                self._done = True
        elif self.variant == "side-by-side":
            self.current = None
            self._done = True
        return event

    # Summary ------------------------------------------------------------------------------

    def summary_fields(self, last_ms: float | None = None) -> dict[str, Any]:
        """Per-side first attempts, the open hold if any, and the overall status."""
        th = self.thresholds
        last_ms = self.last_ms if last_ms is None else last_ms
        sides: dict[str, dict[str, Any]] = {}
        for side in self.sides:
            event = self.first.get(side)
            if event is None and self.current is not None and self.current.side == side:
                hold = self.current
                held = min((last_ms or hold.start_ms) - hold.start_ms, th.target_s * 1000)
                sides[side] = {
                    "held_ms": round(held),
                    "target_reached": held >= th.target_s * 1000,
                    "reason": "session_end",
                    "status": "ended_early",
                    "start_ms": round(hold.start_ms),
                    "end_ms": None,
                    "attempt": hold.attempt,
                    "quality": hold.trace.quality(th.gap_review_ms),
                    "flags": ["session_end"],
                }
            elif event is None:
                sides[side] = {
                    "held_ms": None,
                    "target_reached": False,
                    "reason": None,
                    "status": "not_attempted",
                    "start_ms": None,
                    "end_ms": None,
                    "attempt": 0,
                    "quality": {"status": "invalid"},
                    "flags": [],
                }
            else:
                sides[side] = {
                    key: event[key]
                    for key in ("held_ms", "target_reached", "reason", "status", "start_ms")
                }
                sides[side].update(
                    {
                        "end_ms": event["t_ms"],
                        "attempt": event["attempt"],
                        "quality": event["quality"],
                        "flags": event["flags"],
                    }
                )
            sides[side]["stance_side"] = self._stance(side)
        attempted = [s for s in sides.values() if s["status"] != "not_attempted"]
        statuses = [s["quality"]["status"] for s in attempted]
        if not attempted or "invalid" in statuses:
            quality = "invalid"
        elif "review" in statuses:
            quality = "review"
        else:
            quality = "pass"
        flags = sorted({flag for s in sides.values() for flag in s["flags"]})
        return {
            "variant": self.variant,
            "target_s": th.target_s,
            "holds": sides,
            "hold_s": {
                side: None if s["held_ms"] is None else round(s["held_ms"] / 1000, 2)
                for side, s in sides.items()
            },
            "all_targets_reached": all(s["target_reached"] for s in sides.values()),
            "complete": all(s["status"] != "not_attempted" for s in sides.values()),
            "attempts": len(self.holds),
            "max_gap_ms": round(self.max_gap_ms),
            "references": {k: round(v, 3) for k, v in self.references.items()}
            if self.references
            else None,
            "quality": quality,
            "flags": flags,
        }
