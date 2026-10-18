"""Protocol scorers over `rep_event` lists. Pure functions producing `session_summary` fields.

- `ChairStand30`: CS-30, the number of full stands reached within 30 seconds.
- `FiveTimesSitToStand`: 5xSTS, the time from the first seat-off to the fifth full stand,
  with the clinical 15-second threshold flag and per-rep transition times.

Both count `stand` events, as the clinical protocols do; `rep_event`s (complete
sit-stand-sit cycles) supply the stand-to-sit times and the tracking quality.
- `SingleLegStance`: SLS-01 placeholder, hold time until foot-down or the 30-second cap
  and the hip sway amplitude; the arm-abduction and hop events wait for protocol values.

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
