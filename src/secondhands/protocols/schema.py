"""Versioned protocol definitions, validated at load and when overrides are applied."""

from dataclasses import dataclass, field, replace
from math import isfinite

# Each threshold: (lower bound, upper bound, must be integer).
THRESHOLD_RANGES = {
    "min_joint_confidence": (0.0, 1.0, False),
    "stand_enter": (0.0, 1.5, False),
    "stand_exit": (0.0, 1.5, False),
    "seat_enter": (-0.5, 1.0, False),
    "seat_exit": (-0.5, 1.0, False),
    "confirm_ms": (0, 5000, True),
    "leg_drop_stand_fraction": (0.0, 1.0, False),
    "reference_min_hip_separation": (0.0, 1.0, False),
    "reference_min_leg_drop_separation": (0.0, 3.0, False),
    "reference_stability_window_ms": (0, 5000, True),
    "reference_max_jitter": (0.0, 1.0, False),
    "seated_max_leg_drop": (0.0, 3.0, False),
    "standing_min_leg_drop": (0.0, 3.0, False),
    "max_gap_ms": (1, 60000, True),
    "invalidating_gap_ms": (1, 600000, True),
    "slow_rise_ms": (1, 60000, True),
    "max_attempt_ms": (1000, 3600000, True),
    "stale_frame_ms": (1, 60000, True),
}


class ProtocolError(ValueError):
    """A protocol file or override is malformed."""


def _check_thresholds(thresholds):
    if not isinstance(thresholds, dict):
        raise ProtocolError("thresholds must be an object")
    missing = sorted(set(THRESHOLD_RANGES) - set(thresholds))
    if missing:
        raise ProtocolError(f"Missing thresholds: {', '.join(missing)}")
    unknown = sorted(set(thresholds) - set(THRESHOLD_RANGES))
    if unknown:
        raise ProtocolError(f"Unknown thresholds: {', '.join(unknown)}")
    cleaned = {}
    for name, value in thresholds.items():
        low, high, integer = THRESHOLD_RANGES[name]
        if isinstance(value, bool) or not isinstance(value, int | float) or not isfinite(value):
            raise ProtocolError(f"Threshold {name} must be a finite number")
        if not low <= value <= high:
            raise ProtocolError(f"Threshold {name} must be between {low} and {high}")
        cleaned[name] = int(value) if integer else float(value)
    if not cleaned["stand_exit"] < cleaned["stand_enter"]:
        raise ProtocolError("stand_exit must be below stand_enter")
    if not cleaned["seat_enter"] < cleaned["seat_exit"]:
        raise ProtocolError("seat_enter must be below seat_exit")
    if not cleaned["seat_exit"] < cleaned["stand_exit"]:
        raise ProtocolError("seat_exit must be below stand_exit")
    if cleaned["max_gap_ms"] > cleaned["invalidating_gap_ms"]:
        raise ProtocolError("max_gap_ms must not exceed invalidating_gap_ms")
    return cleaned


def _check_strings(values, name, limit=400):
    if not isinstance(values, list) or not values:
        raise ProtocolError(f"{name} must be a nonempty list of strings")
    for value in values:
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            raise ProtocolError(f"{name} entries must be short nonempty strings")
    return list(values)


@dataclass(frozen=True)
class Protocol:
    id: str
    name: str
    version: str
    draft: bool
    target_reps: int
    timing: str
    instructions: list[str]
    thresholds: dict[str, float | int]
    notes: list[str] = field(default_factory=list)
    overrides: dict[str, float | int] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict):
            raise ProtocolError("Protocol must be an object")
        for key in ("id", "name", "version", "timing"):
            value = data.get(key)
            if not isinstance(value, str) or not value or len(value) > 120:
                raise ProtocolError(f"Protocol {key} must be a short nonempty string")
        if not isinstance(data.get("draft"), bool):
            raise ProtocolError("Protocol draft must be true or false")
        reps = data.get("target_reps")
        if isinstance(reps, bool) or not isinstance(reps, int) or not 1 <= reps <= 100:
            raise ProtocolError("target_reps must be an integer from 1 to 100")
        return cls(
            id=data["id"],
            name=data["name"],
            version=data["version"],
            draft=data["draft"],
            target_reps=reps,
            timing=data["timing"],
            instructions=_check_strings(data.get("instructions"), "instructions"),
            thresholds=_check_thresholds(data.get("thresholds")),
            notes=_check_strings(data.get("notes", ["none"]), "notes"),
        )

    def with_overrides(self, overrides):
        """Return a protocol whose thresholds include validated clinic-view overrides."""
        if overrides is None:
            overrides = {}
        if not isinstance(overrides, dict):
            raise ProtocolError("overrides must be an object of threshold values")
        unknown = sorted(set(overrides) - set(THRESHOLD_RANGES))
        if unknown:
            raise ProtocolError(f"Unknown thresholds: {', '.join(unknown)}")
        merged = _check_thresholds({**self.thresholds, **overrides})
        applied = {name: merged[name] for name in overrides}
        return replace(self, thresholds=merged, overrides=applied)

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "version": self.version,
            "draft": self.draft,
            "target_reps": self.target_reps,
            "timing": self.timing,
            "instructions": list(self.instructions),
            "thresholds": dict(self.thresholds),
            "notes": list(self.notes),
            "overrides": dict(self.overrides),
        }
