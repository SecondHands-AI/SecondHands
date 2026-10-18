"""Deterministic five-times sit-to-stand engine: references, phases, stands, outcome.

The engine is pure: it receives timestamped keypoint samples and commands, keeps its own state,
and never touches a camera, a model, a clock, or storage. Time is the capture clock in
milliseconds. Tracking loss never pauses the clock; a gap that crosses a phase endpoint removes
the precise completion time and keeps the observed elapsed time and the reason.
"""

from collections import deque
from dataclasses import dataclass
from statistics import median
from uuid import uuid4

from secondhands.perception.base import check_keypoints
from secondhands.protocols.schema import Protocol

from .features import Features, compute_features

PHASES = ("seated", "rising", "standing", "lowering", "unknown")
OUTCOMES = ("COMPLETE", "INCOMPLETE", "INTERRUPTED", "INVALID")


@dataclass(frozen=True)
class Sample:
    frame_id: int
    captured_ms: int
    keypoints: list[list[float]] | None
    width: int
    height: int


class EngineError(ValueError):
    """A command was rejected; the message is safe to show to the operator."""


def _band(phase):
    return {"seated": "seated", "standing": "standing"}.get(phase, "middle")


def _new_id():
    return uuid4().hex[:12]


class FiveStandEngine:
    def __init__(self, protocol: Protocol):
        self.protocol = protocol
        self.t = protocol.thresholds
        self.state = "setup"  # setup | ready | running | ended
        self.references = {}
        self.latest = None  # (Sample, Features)
        self.recent = deque(maxlen=64)  # (captured_ms, hip_height) of valid setup frames
        self.cue_ms = None
        self.phase = "unknown"
        self.reps = 0
        self.cycles = 0
        self.events = []
        self.observations = []
        self.trace = []
        self.outcome = None
        self.completion_ms = None
        self.elapsed_ms = 0
        self.reasons = []
        self.invalid = False
        # Phase machine bookkeeping.
        self.candidate = None  # (target phase, first qualifying captured_ms)
        self.rising_start = None
        self.lowering_start = None
        self.peak_relative = None
        self.stand_times = []
        self.last_valid_ms = None
        self.gap_since = None
        self.phase_before_gap = None
        self.last_sample_ms = None
        self.uncertain_cue = None  # attached to the next confirmed event after a crossing gap

    # ----- references and setup -------------------------------------------------------

    def relative_hip_height(self, hip_height):
        if hip_height is None or len(self.references) < 2:
            return None
        low = self.references["seated"]["features"]["hip_height"]
        high = self.references["standing"]["features"]["hip_height"]
        return (hip_height - low) / (high - low)

    def relative_leg_drop(self, leg_drop):
        if leg_drop is None or len(self.references) < 2:
            return None
        low = self.references["seated"]["features"]["leg_drop"]
        high = self.references["standing"]["features"]["leg_drop"]
        return (leg_drop - low) / (high - low)

    def capture_reference(self, position, now_ms):
        if position not in ("seated", "standing"):
            raise EngineError("Reference position must be seated or standing")
        if self.state not in ("setup", "ready"):
            raise EngineError("References can only be captured before the attempt starts")
        if self.latest is None:
            raise EngineError("No frame has been captured yet")
        sample, features = self.latest
        if now_ms - sample.captured_ms > self.t["stale_frame_ms"]:
            raise EngineError("The latest frame is stale; keep the preview running and retry")
        if not features.valid:
            raise EngineError("Reference rejected: " + ", ".join(features.reasons))
        keypoints = sample.keypoints
        minimum = self.t["min_joint_confidence"]
        for index, name in ((13, "left knee"), (14, "right knee")):
            if keypoints[index][2] < minimum:
                raise EngineError(f"Reference rejected: {name} not tracked")
        recent = list(self.recent)
        cutoff = sample.captured_ms - self.t["reference_stability_window_ms"]
        start = max((i for i, (t, _) in enumerate(recent) if t <= cutoff), default=0)
        window = recent[start:]
        if (
            len(window) < 2
            or window[-1][0] - window[0][0] < self.t["reference_stability_window_ms"]
            or max(hip for _, hip in window) - min(hip for _, hip in window)
            > self.t["reference_max_jitter"]
        ):
            raise EngineError("Reference rejected: hold still for a moment and retry")
        if position == "seated" and features.leg_drop > self.t["seated_max_leg_drop"]:
            raise EngineError("Reference rejected: leg geometry does not look seated")
        if position == "standing" and features.leg_drop < self.t["standing_min_leg_drop"]:
            raise EngineError("Reference rejected: leg geometry does not look like a full stand")
        other = self.references.get("standing" if position == "seated" else "seated")
        if other is not None:
            current = features.to_dict()
            seated_f = current if position == "seated" else other["features"]
            standing_f = other["features"] if position == "seated" else current
            hip_gap = standing_f["hip_height"] - seated_f["hip_height"]
            drop_gap = standing_f["leg_drop"] - seated_f["leg_drop"]
            if hip_gap < self.t["reference_min_hip_separation"]:
                raise EngineError("Reference rejected: standing hips are not clearly above seated")
            if drop_gap < self.t["reference_min_leg_drop_separation"]:
                raise EngineError(
                    "Reference rejected: seated and standing leg geometry too similar"
                )
        reference = {
            "id": _new_id(),
            "position": position,
            "frame_id": sample.frame_id,
            "captured_ms": sample.captured_ms,
            "accepted": True,
            "image_url": None,
            "keypoints": [list(point) for point in keypoints],
            "features": features.to_dict(),
        }
        self.references[position] = reference
        if len(self.references) == 2:
            self.references["seated"]["features"]["relative_hip_height"] = 0.0
            self.references["standing"]["features"]["relative_hip_height"] = 1.0
            self.state = "ready"
        else:
            self.state = "setup"
        return reference

    def start(self, cue_ms):
        if self.state == "running":
            raise EngineError("The attempt is already running")
        if self.state == "ended":
            raise EngineError("This attempt has ended; open a new one")
        if len(self.references) < 2:
            raise EngineError("Capture and accept the seated and standing references first")
        if self.latest is None:
            raise EngineError("No frame has been captured yet")
        sample, features = self.latest
        if cue_ms - sample.captured_ms > self.t["stale_frame_ms"] or not features.valid:
            raise EngineError("Start rejected: the person is not currently tracked")
        relative = self.relative_hip_height(features.hip_height)
        if relative is None or relative > self.t["seat_exit"]:
            raise EngineError("Start rejected: sit down fully before the cue")
        self.state = "running"
        self.cue_ms = int(cue_ms)
        self.phase = "seated"
        self.last_valid_ms = self.cue_ms
        return self.cue_ms

    # ----- frames -------------------------------------------------------------------------

    def observe(self, sample: Sample):
        """Process one frame and return the pose fields plus any new events."""
        if self.last_sample_ms is not None and sample.captured_ms <= self.last_sample_ms:
            raise EngineError("Capture timestamps must strictly increase")
        self.last_sample_ms = sample.captured_ms
        keypoints = check_keypoints(sample.keypoints) if sample.keypoints else None
        sample = Sample(sample.frame_id, sample.captured_ms, keypoints, sample.width, sample.height)
        features = compute_features(
            keypoints, sample.width, sample.height, self.t["min_joint_confidence"]
        )
        self.latest = (sample, features)
        events = []
        if self.state in ("setup", "ready"):
            if features.valid:
                if self.recent and sample.captured_ms - self.recent[-1][0] > self.t["max_gap_ms"]:
                    self.recent.clear()
                self.recent.append((sample.captured_ms, features.hip_height))
            else:
                self.recent.clear()
            phase = self._static_phase(features)
        elif self.state == "running":
            if sample.captured_ms >= self.cue_ms:
                events = self._step(sample, features)
            phase = self.phase if features.valid else "unknown"
        else:
            phase = "unknown"
        return self._pose(sample, features, phase), events

    def _static_phase(self, features):
        relative = self.relative_hip_height(features.hip_height) if features.valid else None
        if relative is None:
            return "unknown"
        if relative <= self.t["seat_exit"]:
            return "seated"
        if relative >= self.t["stand_exit"]:
            return "standing"
        return "unknown"

    def _pose(self, sample, features, phase):
        relative = self.relative_hip_height(features.hip_height) if features.valid else None
        if self.state == "running":
            elapsed = max(0, sample.captured_ms - self.cue_ms)
        else:
            elapsed = self.elapsed_ms
        return {
            "frame_id": sample.frame_id,
            "captured_ms": sample.captured_ms,
            "keypoints": sample.keypoints or [],
            "angles": {
                "left_knee": features.left_knee,
                "right_knee": features.right_knee,
                "trunk_lean": features.trunk_lean,
            },
            "width": sample.width,
            "height": sample.height,
            "elapsed_ms": int(elapsed),
            "phase": phase,
            "reps": self.reps,
            "quality": {"valid": features.valid, "reasons": list(features.reasons)},
            "features": {"hip_height": features.hip_height, "relative_hip_height": relative},
        }

    # ----- running state machine --------------------------------------------------------

    def _step(self, sample: Sample, features: Features):
        t = sample.captured_ms
        events = []
        if t - self.cue_ms > self.t["max_attempt_ms"]:
            self._observe(
                "quality",
                "time_limit",
                t - self.cue_ms,
                None,
                "Time limit reached",
                f"The attempt passed {self.t['max_attempt_ms']} ms without a fifth stand.",
            )
            self._finish(t, "INCOMPLETE", "Attempt exceeded the protocol time limit")
            self._trace(sample, features, "unknown")
            return events
        if not features.valid:
            if self.gap_since is None:
                self.gap_since = self.last_valid_ms
                self.phase_before_gap = self.phase
            self._trace(sample, features, "unknown")
            return events
        relative = self.relative_hip_height(features.hip_height)
        leg_relative = self.relative_leg_drop(features.leg_drop)
        gap_ms = None
        if self.gap_since is not None:
            gap_ms = t - self.gap_since
            if gap_ms > self.t["max_gap_ms"]:
                self._observe(
                    "quality",
                    "tracking_gap",
                    self.gap_since - self.cue_ms,
                    t - self.cue_ms,
                    "Tracking lost",
                    f"No valid pose for {gap_ms} ms; the clock kept running.",
                )
            else:
                gap_ms = None
        self.gap_since = None
        self.last_valid_ms = t
        self._advance(t, relative, leg_relative, events)
        if gap_ms is not None:
            self._check_gap_crossing(t, gap_ms, relative, events)
        self._trace(sample, features, self.phase)
        return events

    def _check_gap_crossing(self, t, gap_ms, relative, events):
        before = self.phase_before_gap
        if relative <= self.t["seat_exit"]:
            after = "seated"
        elif relative >= self.t["stand_exit"]:
            after = "standing"
        else:
            after = "middle"
        crossed = after != _band(before) and not (
            before in ("seated", "standing") and after == "middle"
        )
        if gap_ms > self.t["invalidating_gap_ms"]:
            reason = f"Tracking gap of {gap_ms} ms could hide a stand or a return to the chair"
        elif crossed:
            reason = f"Tracking gap of {gap_ms} ms crossed the {before} endpoint"
        else:
            if before in ("seated", "standing") and after == "middle":
                for event in events:
                    event["cues"].append("Onset uncertain: tracking gap before this phase")
            return
        self._observe(
            "quality",
            "gap_crossed_endpoint",
            t - gap_ms - self.cue_ms,
            t - self.cue_ms,
            "Gap crossed an endpoint",
            reason + "; the automatic completion time is withheld.",
        )
        if not self.invalid:
            self.invalid = True
            self.reasons.append(reason)
        cue = "Timing uncertain: tracking gap crossed this endpoint"
        if events:
            for event in events:
                event["cues"].append(cue)
        else:
            self.uncertain_cue = cue
        if self.outcome == "COMPLETE":
            self.outcome = "INVALID"
            self.completion_ms = None

    def _advance(self, t, relative, leg_relative, events):
        th = self.t
        standing_now = relative >= th["stand_enter"] and (
            leg_relative is None or leg_relative >= th["leg_drop_stand_fraction"]
        )
        stand_hold = relative >= th["stand_exit"]
        seated_now = relative <= th["seat_enter"]
        seat_hold = relative <= th["seat_exit"]

        if self.phase == "seated":
            if relative > th["seat_exit"]:
                self.phase = "rising"
                self.rising_start = t
                self.peak_relative = relative
                self.candidate = None
        if self.phase == "rising":
            self.peak_relative = max(self.peak_relative or relative, relative)
            if self.candidate is None and standing_now:
                self.candidate = ("standing", t)
            elif self.candidate is not None and not stand_hold:
                self.candidate = None
            if self.candidate is not None and t - self.candidate[1] >= th["confirm_ms"]:
                self._confirm_stand(t, relative, events)
            elif self.candidate is None and seated_now:
                self.phase = "seated"
                self._observe(
                    "movement",
                    "partial_rise",
                    self.rising_start - self.cue_ms,
                    t - self.cue_ms,
                    "Partial rise",
                    f"Hips reached {self.peak_relative:.2f} of the standing reference and "
                    "returned to the chair; not counted.",
                    rep=self.reps + 1,
                )
                self.rising_start = None
            return
        if self.phase == "standing":
            if not stand_hold:
                self.phase = "lowering"
                self.lowering_start = t
                self.candidate = None
            else:
                return
        if self.phase == "lowering":
            if self.candidate is None and seated_now:
                self.candidate = ("seated", t)
            elif self.candidate is not None and not seat_hold:
                self.candidate = None
            if self.candidate is not None and t - self.candidate[1] >= th["confirm_ms"]:
                self._confirm_seated(t, events)
            elif self.candidate is None and standing_now:
                self.phase = "standing"
                self.lowering_start = None

    def _confirm_stand(self, t, relative, events):
        first = self.candidate[1]
        self.candidate = None
        self.phase = "standing"
        self.reps += 1
        rise_ms = first - (self.rising_start if self.rising_start is not None else first)
        cues = []
        if rise_ms > self.t["slow_rise_ms"]:
            cues.append("Slow rise")
            self._observe(
                "movement",
                "slow_rise",
                self.rising_start - self.cue_ms,
                first - self.cue_ms,
                "Slow rise",
                f"Rise {self.reps} took {rise_ms} ms, above the "
                f"{self.t['slow_rise_ms']} ms setting.",
                rep=self.reps,
            )
        if relative < 0.9:
            self._observe(
                "movement",
                "stand_below_reference",
                first - self.cue_ms,
                None,
                "Stand below reference",
                f"Stand {self.reps} reached {relative:.2f} of the standing reference hip height.",
                rep=self.reps,
            )
        self.stand_times.append(first)
        self.rising_start = None
        events.append(self._event(self.reps, "standing", rise_ms, rise_ms, first, cues))
        if self.reps >= self.protocol.target_reps:
            self.completion_ms = first - self.cue_ms
            self._finish(first, "COMPLETE", "Fifth stand confirmed")

    def _confirm_seated(self, t, events):
        first = self.candidate[1]
        self.candidate = None
        self.phase = "seated"
        self.cycles += 1
        lowering_ms = first - (self.lowering_start if self.lowering_start is not None else first)
        self.lowering_start = None
        events.append(self._event(self.reps, "seated", lowering_ms, None, first, []))

    def _event(self, rep, phase, duration_ms, rise_ms, captured_ms, cues):
        if self.uncertain_cue:
            cues = [*cues, self.uncertain_cue]
            self.uncertain_cue = None
        event = {
            "id": _new_id(),
            "exercise": self.protocol.id,
            "rep": rep,
            "phase": phase,
            "duration_ms": int(duration_ms),
            "rise_ms": None if rise_ms is None else int(rise_ms),
            "t_ms": int(captured_ms - self.cue_ms),
            "source": "rules",
            "cues": cues,
        }
        self.events.append(event)
        return event

    def _observe(self, kind, code, t_ms, end_ms, title, description, rep=None):
        self.observations.append(
            {
                "id": _new_id(),
                "kind": kind,
                "code": code,
                "t_ms": int(t_ms),
                "end_ms": None if end_ms is None else int(end_ms),
                "rep": rep,
                "title": title,
                "description": description,
            }
        )

    def _trace(self, sample, features, phase):
        self.trace.append(
            {
                "t_ms": int(sample.captured_ms - self.cue_ms),
                "frame_id": sample.frame_id,
                "hip_height": features.hip_height if features.valid else None,
                "relative_hip_height": (
                    self.relative_hip_height(features.hip_height) if features.valid else None
                ),
                "phase": phase,
                "valid": features.valid,
                "keypoints": sample.keypoints or [],
            }
        )

    # ----- ending ---------------------------------------------------------------------------

    def _finish(self, now_ms, outcome, reason):
        self.state = "ended"
        self.candidate = None
        if self.invalid and outcome == "COMPLETE":
            outcome = "INVALID"
            self.completion_ms = None
        self.outcome = outcome
        self.reasons.append(reason)
        self.elapsed_ms = int(max(now_ms, self.last_sample_ms or now_ms) - self.cue_ms)

    def end(self, now_ms, outcome, reason):
        """End the attempt from outside: stop, pause, disconnect, failure, protocol change."""
        if outcome not in ("INTERRUPTED", "INCOMPLETE"):
            raise EngineError("External endings are interrupted or incomplete")
        if self.state == "ended":
            return
        if self.state == "running":
            self._finish(now_ms, outcome, reason)
        else:
            self.state = "ended"
            self.outcome = outcome
            self.elapsed_ms = 0
            self.reasons.append(reason)

    # ----- record -----------------------------------------------------------------------------

    def quality(self):
        reasons = []
        for observation in self.observations:
            if observation["kind"] == "quality" and observation["title"] not in reasons:
                reasons.append(observation["title"])
        return {"valid": not reasons and not self.invalid, "reasons": reasons}

    def median_rep_ms(self):
        if len(self.stand_times) < 2:
            return None
        gaps = [b - a for a, b in zip(self.stand_times[:-1], self.stand_times[1:], strict=True)]
        return int(median(gaps))

    def record(self):
        """Protocol, references, events, trace, observations and outcome fields."""
        return {
            "protocol": self.protocol.to_dict(),
            "references": [
                self.references[k] for k in ("seated", "standing") if k in self.references
            ],
            "events": list(self.events),
            "trace": list(self.trace),
            "observations": list(self.observations),
            "reps": self.reps,
            "cycles": self.cycles,
            "outcome": self.outcome,
            "completion_ms": self.completion_ms,
            "elapsed_ms": int(self.elapsed_ms),
            "median_rep_ms": self.median_rep_ms(),
            "form_score": None,
            "reasons": list(self.reasons),
            "quality": self.quality(),
            "cue_ms": self.cue_ms,
        }
