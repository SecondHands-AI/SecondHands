"""Protocol scorers over `rep_event` lists. Pure functions producing `session_summary` fields.

- `ChairStand30`: CS-30, the number of full stands reached within 30 seconds.
- `FiveTimesSitToStand`: 5xSTS, the time from the first seat-off to the fifth full stand,
  with the clinical 15-second threshold flag and per-rep transition times.

Both count `stand` events, as the clinical protocols do; `rep_event`s (complete
sit-stand-sit cycles) supply the stand-to-sit times and the tracking quality.
- `SingleLegStance`: SLS-01 placeholder, hold time until foot-down or the 30-second cap
  and the hip sway amplitude; the arm-abduction and hop events wait for protocol values.
- `TwoMinuteStep`: the step test's right-knee count against the published P25 to P75
  bands when the caller supplies age and reference group (never inferred from video).
- `BalanceHold`: the per-side hold times against the task target; the custom tasks have
  no clinical reference and are classified `reference_not_applicable`.

Reference values are copied from `Wiki/MotionVitals AI/Protocols/BENCHMARKS_AND_EXAMPLE_DATA.md`
and each score names its `reference_source`; they are display conventions, not diagnoses.

The walking tests score themselves inside their timers (`gait.GaitSpeedTimer.summary`
and `tug.TugTimer.summary`), because their events are line crossings and phases rather
than repetitions; `REFERENCES` lists every clinical reference value the session
summaries use, with its source, so the Clinic view and the export can cite them.
"""

from dataclasses import dataclass
from statistics import median
from typing import Any

from .gait import GAIT_REFERENCE_SOURCE, GAIT_REFERENCE_SPEED_M_S
from .tug import TUG_REFERENCE_S, TUG_REFERENCE_SOURCE

REFERENCES: dict[str, dict[str, Any]] = {
    "5xsts": {
        "value": 15.0,
        "unit": "s",
        "rule": "longer than 15 s is flagged above_threshold",
        "source": "Project 5xSTS protocol threshold (Wiki/MotionVitals AI/Protocols); the "
        "Bohannon 2006 age bands in BENCHMARKS_AND_EXAMPLE_DATA.md section 1 are not "
        "applied automatically",
    },
    "gait-4m": {
        "value": GAIT_REFERENCE_SPEED_M_S,
        "unit": "m/s",
        "rule": "at or below 0.8 m/s (5.0 s or longer over 4 m) is flagged below_reference",
        "source": GAIT_REFERENCE_SOURCE,
    },
    "tug": {
        "value": TUG_REFERENCE_S,
        "unit": "s",
        "rule": "12 s or longer is flagged above_reference",
        "source": TUG_REFERENCE_SOURCE,
    },
}


def _reps(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [event for event in events if event.get("type") == "rep_event"]


def _stands(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [event for event in events if event.get("type") == "stand"]


def _median_ms(values: list[float]) -> int | None:
    return round(median(values)) if values else None


@dataclass(frozen=True)
class ChairStand30:
    window_s: float = 30.0
    rise_s: float = 2.0

    def score(self, events: list[dict[str, Any]], start_ms: float | None = None) -> dict:
        """Count full stands within the window after `start_ms`.

        `start_ms` defaults to the first rise start, so a replay without a clock still
        scores the first 30 seconds of activity. Stand-to-sit times come from the
        completed cycles (`rep_event`s) inside the window.
        """
        stands = _stands(events)
        if start_ms is None:
            start_ms = stands[0]["rise_start_ms"] if stands else 0
        counted = [stand for stand in stands if stand["t_ms"] - start_ms <= self.window_s * 1000]
        cycles = [rep for rep in _reps(events) if rep["rep"] <= len(counted)]
        rises = [stand["rise_ms"] for stand in counted]
        flags = sorted({flag for rep in cycles for flag in rep.get("flags", [])})
        slow = sum(1 for stand in counted if stand["rise_ms"] > self.rise_s * 1000)
        if slow and "slow_rise" not in flags:
            flags.append("slow_rise")
        return {
            "protocol": "cs-30",
            "reps": len(counted),
            "window_s": self.window_s,
            "median_rise_ms": _median_ms(rises),
            "median_rep_ms": _median_ms([rep["duration_ms"] for rep in cycles]),
            "slow_rises": slow,
            "flags": flags,
        }


@dataclass(frozen=True)
class FiveTimesSitToStand:
    target_reps: int = 5
    threshold_s: float = 15.0

    def score(self, events: list[dict[str, Any]]) -> dict[str, Any]:
        """Time from the first seat-off to the fifth full stand, with per-rep transitions."""
        stands = _stands(events)[: self.target_reps]
        cycles = {rep["rep"]: rep for rep in _reps(events)}
        complete = len(stands) >= self.target_reps
        total_ms = stands[-1]["t_ms"] - stands[0]["rise_start_ms"] if complete else None
        transitions = [
            {
                "rep": stand["rep"],
                "sit_to_stand_ms": stand["rise_ms"],
                "stand_to_sit_ms": cycles[stand["rep"]]["sit_ms"]
                if stand["rep"] in cycles
                else None,
            }
            for stand in stands
        ]
        reps = [cycles[stand["rep"]] for stand in stands if stand["rep"] in cycles]
        statuses = [rep.get("quality", {}).get("status", "pass") for rep in reps]
        if not complete or "invalid" in statuses:
            status = "invalid"
        elif "review" in statuses:
            status = "review"
        else:
            status = "pass"
        flags = sorted(
            {flag for rep in reps for flag in rep.get("flags", [])}
            | {flag for stand in stands for flag in stand.get("flags", [])}
        )
        if not complete:
            flags.append("incomplete")
        if total_ms is not None and total_ms > self.threshold_s * 1000:
            flags.append("above_threshold")
        sits = [t["stand_to_sit_ms"] for t in transitions if t["stand_to_sit_ms"] is not None]
        return {
            "protocol": "5xsts",
            "reps": len(stands),
            "complete": complete,
            "total_s": round(total_ms / 1000, 2) if total_ms is not None else None,
            "threshold_s": self.threshold_s,
            "above_threshold": bool(total_ms is not None and total_ms > self.threshold_s * 1000),
            "transitions": transitions,
            "median_sit_to_stand_ms": _median_ms([stand["rise_ms"] for stand in stands]),
            "median_stand_to_sit_ms": _median_ms(sits),
            "quality": status,
            "flags": flags,
        }


@dataclass(frozen=True)
class SingleLegStance:
    """Placeholder SLS-01 scorer. `samples` are `(t_ms, foot_down, hip_x, hip_y)` tuples."""

    cap_s: float = 30.0
    cm_per_unit: float | None = None

    def score(self, samples: list[tuple[float, bool, float | None, float | None]]) -> dict:
        if not samples:
            return {
                "protocol": "sls-01",
                "hold_s": 0.0,
                "sway_amplitude": None,
                "flags": ["no_data"],
            }
        start = samples[0][0]
        end = start + self.cap_s * 1000
        hold_end = end
        flags: list[str] = []
        xs: list[float] = []
        for t_ms, foot_down, hip_x, _ in samples:
            if t_ms > end:
                break
            if foot_down:
                hold_end = t_ms
                flags.append("foot_down")
                break
            if hip_x is not None:
                xs.append(hip_x)
        sway = (max(xs) - min(xs)) if len(xs) > 1 else None
        if sway is not None and self.cm_per_unit is not None:
            sway = sway * self.cm_per_unit
        return {
            "protocol": "sls-01",
            "hold_s": round((hold_end - start) / 1000, 2),
            "capped": hold_end == end and "foot_down" not in flags,
            "sway_amplitude": round(sway, 4) if sway is not None else None,
            "sway_unit": "cm" if self.cm_per_unit is not None else "normalized",
            "flags": flags,
        }


# BENCHMARKS_AND_EXAMPLE_DATA.md section 4: RehabMeasures 2-Minute Step Test normative
# tables, 25th to 75th percentile of qualifying right-knee raises in 120 s, by age band
# and the source's male/female reference groups. Counts outside 60 to 94 years have no band.
STEP_TEST_REFERENCE_SOURCE = (
    "RehabMeasures 2-Minute Step Test normative tables (P25-P75), as copied in "
    "Wiki/MotionVitals AI/Protocols/BENCHMARKS_AND_EXAMPLE_DATA.md section 4"
)
STEP_TEST_REFERENCE_BANDS: tuple[dict[str, Any], ...] = (
    {"age": (60, 64), "male": (87, 115), "female": (75, 107)},
    {"age": (65, 69), "male": (86, 116), "female": (73, 107)},
    {"age": (70, 74), "male": (80, 110), "female": (68, 101)},
    {"age": (75, 79), "male": (73, 109), "female": (68, 100)},
    {"age": (80, 84), "male": (71, 103), "female": (60, 91)},
    {"age": (85, 89), "male": (59, 91), "female": (55, 85)},
    {"age": (90, 94), "male": (52, 86), "female": (44, 72)},
)
BALANCE_REFERENCE_SOURCE = {
    "side-by-side": (
        "SPPB balance item, feet together up to 10 s; Wiki/MotionVitals AI/"
        "clinical-performance-library.md (SPPB rows). No side-by-side protocol file yet "
        "(BENCHMARKS_AND_EXAMPLE_DATA.md, scope note); no percentile table adopted."
    ),
    "forward-knee-lift": (
        "BENCHMARKS_AND_EXAMPLE_DATA.md section 5: no validated benchmark; 5 s is the "
        "user-selected task target"
    ),
    "side-leg-lift": (
        "BENCHMARKS_AND_EXAMPLE_DATA.md section 6: no validated benchmark; 5 s is the "
        "user-selected task target"
    ),
}


def step_reference_band(age: int | None, reference_group: str | None) -> dict[str, Any] | None:
    """The P25-P75 band for an age and source reference group, or `None` outside the table."""
    if age is None or reference_group not in ("male", "female"):
        return None
    for row in STEP_TEST_REFERENCE_BANDS:
        low, high = row["age"]
        if low <= age <= high:
            p25, p75 = row[reference_group]
            return {"age_band": list(row["age"]), "group": reference_group, "p25": p25, "p75": p75}
    return None


@dataclass(frozen=True)
class TwoMinuteStep:
    """Score the two-minute step test from `StepTestCounter.summary_fields()`."""

    window_s: float = 120.0

    def score(
        self,
        fields: dict[str, Any],
        age: int | None = None,
        reference_group: str | None = None,
        protocol_deviation: bool = False,
    ) -> dict[str, Any]:
        steps = int(fields.get("steps") or 0)
        complete = bool(fields.get("complete"))
        band = step_reference_band(age, reference_group)
        flags = list(fields.get("flags") or [])
        if not complete:
            flags.append("incomplete")
        if band is None or not complete or protocol_deviation:
            comparison = "reference_not_applicable"
        elif steps < band["p25"]:
            comparison = "below_reference_band"
        elif steps > band["p75"]:
            comparison = "above_reference_band"
        else:
            comparison = "within_reference_band"
        return {
            "protocol": "step-2min",
            "steps": steps,
            "left_steps": fields.get("left_steps"),
            "steps_per_minute": fields.get("steps_per_minute"),
            "window_s": self.window_s,
            "elapsed_s": round((fields.get("elapsed_ms") or 0) / 1000, 2),
            "complete": complete,
            "status": fields.get("status", "not_attempted"),
            "rests": fields.get("rests", 0),
            "reference": {
                "source": STEP_TEST_REFERENCE_SOURCE,
                "band": band,
                "bands": [
                    {"age": list(r["age"]), "male": list(r["male"]), "female": list(r["female"])}
                    for r in STEP_TEST_REFERENCE_BANDS
                ],
                "comparison": comparison,
            },
            "reference_source": STEP_TEST_REFERENCE_SOURCE,
            "flags": sorted(set(flags)),
        }


@dataclass(frozen=True)
class BalanceHold:
    """Score the balance holds from `BalanceHoldTimer.summary_fields()`."""

    variant: str = "side-by-side"
    target_s: float = 5.0
    protocol: str = ""

    def score(self, fields: dict[str, Any]) -> dict[str, Any]:
        holds = fields.get("holds") or {}
        sides = {
            side: {
                "hold_s": None if h.get("held_ms") is None else round(h["held_ms"] / 1000, 2),
                "target_reached": bool(h.get("target_reached")),
                "status": h.get("status"),
                "reason": h.get("reason"),
                "stance_side": h.get("stance_side"),
            }
            for side, h in holds.items()
        }
        source = BALANCE_REFERENCE_SOURCE.get(
            self.variant, BALANCE_REFERENCE_SOURCE["side-by-side"]
        )
        return {
            "protocol": self.protocol or f"balance-{self.variant}",
            "variant": self.variant,
            "target_s": self.target_s,
            "sides": sides,
            "all_targets_reached": bool(fields.get("all_targets_reached")),
            "complete": bool(fields.get("complete")),
            "reference": {
                "source": source,
                "target_s": self.target_s,
                "classification": "reference_not_applicable",
            },
            "reference_source": source,
            "quality": fields.get("quality", "invalid"),
            "flags": list(fields.get("flags") or []),
        }
