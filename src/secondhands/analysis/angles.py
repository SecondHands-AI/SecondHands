"""Joint angles and pose features from one `Keypoints` frame. Pure functions, no I/O.

Every function tolerates low-confidence joints by returning `None`, never `NaN`.
Normalized coordinates are stretched by the image aspect ratio before measuring, so
angles and lengths use equal units on both axes.

Finding from the frontal camera (2026-10-17): the two-dimensional knee angle barely
changes between sitting and standing because the thighs point at the lens. Sit-to-stand
therefore uses the **leg drop**: the vertical distance from the hip midpoint to the knee
midpoint divided by the torso length. It sits near 0.1 to 0.5 when seated and near 0.9
to 1.3 when standing from the front. Knee angles stay available as a secondary check.
"""

from math import atan2, degrees, exp, hypot
from typing import Any

from secondhands.perception.base import JOINT_INDEX, Keypoints

Point = tuple[float, float]

DEFAULT_MIN_CONFIDENCE = 0.5
MIN_TORSO_LENGTH = 0.02


def joint_angle(a: Point, b: Point, c: Point) -> float | None:
    """Angle at `b` between segments `b->a` and `b->c`, in degrees in [0, 180]."""
    ax, ay = a[0] - b[0], a[1] - b[1]
    cx, cy = c[0] - b[0], c[1] - b[1]
    if (ax == 0 and ay == 0) or (cx == 0 and cy == 0):
        return None
    cross = ax * cy - ay * cx
    dot = ax * cx + ay * cy
    return abs(degrees(atan2(cross, dot)))


def _points(keypoints: Keypoints, min_confidence: float) -> dict[str, Point | None]:
    width, height = keypoints.image_size
    aspect = width / height
    points: dict[str, Point | None] = {}
    for name, index in JOINT_INDEX.items():
        x, y, confidence = keypoints.joints[index]
        points[name] = (x * aspect, y) if confidence >= min_confidence else None
    return points


def _mid(a: Point | None, b: Point | None) -> Point | None:
    if a is None or b is None:
        return None
    return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)


def _angle_or_none(a: Point | None, b: Point | None, c: Point | None) -> float | None:
    if a is None or b is None or c is None:
        return None
    return joint_angle(a, b, c)


def knee_angles(
    keypoints: Keypoints, min_confidence: float = DEFAULT_MIN_CONFIDENCE
) -> tuple[float | None, float | None]:
    """Left and right hip-knee-ankle angles. Unreliable from a frontal camera."""
    p = _points(keypoints, min_confidence)
    return (
        _angle_or_none(p["left_hip"], p["left_knee"], p["left_ankle"]),
        _angle_or_none(p["right_hip"], p["right_knee"], p["right_ankle"]),
    )


def hip_angles(
    keypoints: Keypoints, min_confidence: float = DEFAULT_MIN_CONFIDENCE
) -> tuple[float | None, float | None]:
    """Left and right shoulder-hip-knee angles."""
    p = _points(keypoints, min_confidence)
    return (
        _angle_or_none(p["left_shoulder"], p["left_hip"], p["left_knee"]),
        _angle_or_none(p["right_shoulder"], p["right_hip"], p["right_knee"]),
    )


def trunk_lean(
    keypoints: Keypoints, min_confidence: float = DEFAULT_MIN_CONFIDENCE
) -> float | None:
    """Angle of the hip-midpoint to shoulder-midpoint line against vertical, in degrees."""
    p = _points(keypoints, min_confidence)
    shoulders = _mid(p["left_shoulder"], p["right_shoulder"])
    hips = _mid(p["left_hip"], p["right_hip"])
    if shoulders is None or hips is None:
        return None
    if hypot(shoulders[0] - hips[0], shoulders[1] - hips[1]) < MIN_TORSO_LENGTH:
        return None
    return abs(degrees(atan2(shoulders[0] - hips[0], hips[1] - shoulders[1])))


def leg_drop(keypoints: Keypoints, min_confidence: float = DEFAULT_MIN_CONFIDENCE) -> float | None:
    """Knee midpoint below the hip midpoint, in torso lengths. Needs both hips and a knee."""
    p = _points(keypoints, min_confidence)
    shoulders = _mid(p["left_shoulder"], p["right_shoulder"])
    hips = _mid(p["left_hip"], p["right_hip"])
    if shoulders is None or hips is None:
        return None
    torso = hypot(shoulders[0] - hips[0], shoulders[1] - hips[1])
    if torso < MIN_TORSO_LENGTH:
        return None
    knees = [point for point in (p["left_knee"], p["right_knee"]) if point is not None]
    if not knees:
        return None
    knee_y = sum(point[1] for point in knees) / len(knees)
    return (knee_y - hips[1]) / torso


def hip_height(
    keypoints: Keypoints,
    seated_y: float,
    standing_y: float,
    min_confidence: float = DEFAULT_MIN_CONFIDENCE,
) -> float | None:
    """Hip midpoint height as 0 at the seated reference and 1 at the standing reference."""
    p = _points(keypoints, min_confidence)
    hips = _mid(p["left_hip"], p["right_hip"])
    if hips is None or seated_y == standing_y:
        return None
    return (seated_y - hips[1]) / (seated_y - standing_y)


def symmetry(left: float | None, right: float | None) -> float | None:
    """Left/right difference as a percentage of the larger value."""
    if left is None or right is None:
        return None
    larger = max(abs(left), abs(right))
    if larger == 0:
        return 0.0
    return abs(left - right) / larger * 100


def visible_count(keypoints: Keypoints, min_confidence: float = DEFAULT_MIN_CONFIDENCE) -> int:
    return sum(1 for _, _, confidence in keypoints.joints if confidence >= min_confidence)


def features(
    keypoints: Keypoints | None, min_confidence: float = DEFAULT_MIN_CONFIDENCE
) -> dict[str, Any]:
    """Every feature the rep counters use, computed once per frame."""
    if keypoints is None:
        return {
            "leg_drop": None,
            "knee": None,
            "left_knee": None,
            "right_knee": None,
            "trunk_lean": None,
            "symmetry": None,
            "visible": 0,
            "core_confidence": 0.0,
        }
    left_knee, right_knee = knee_angles(keypoints, min_confidence)
    knees = [angle for angle in (left_knee, right_knee) if angle is not None]
    core = [
        keypoints.joint(name)[2]
        for name in ("left_shoulder", "right_shoulder", "left_hip", "right_hip")
    ]
    core += [max(keypoints.joint("left_knee")[2], keypoints.joint("right_knee")[2])]
    return {
        "leg_drop": leg_drop(keypoints, min_confidence),
        "knee": sum(knees) / len(knees) if knees else None,
        "left_knee": left_knee,
        "right_knee": right_knee,
        "trunk_lean": trunk_lean(keypoints, min_confidence),
        "symmetry": symmetry(left_knee, right_knee),
        "visible": visible_count(keypoints, min_confidence),
        "core_confidence": min(core),
    }


class ExponentialSmoother:
    """First-order exponential smoothing with a time constant in milliseconds.

    `update(value, t_ms)` returns the smoothed value; a `None` input returns the previous
    estimate unchanged and a `None` estimate until the first valid sample. The weight of a
    new sample is `1 - exp(-dt / time_constant_ms)`, so irregular frame times are fine.
    """

    def __init__(self, time_constant_ms: float = 120.0):
        if time_constant_ms < 0:
            raise ValueError("Time constant must be nonnegative")
        self.time_constant_ms = time_constant_ms
        self.value: float | None = None
        self.last_ms: float | None = None

    def update(self, value: float | None, t_ms: float) -> float | None:
        if value is None:
            return self.value
        if self.value is None or self.last_ms is None or self.time_constant_ms == 0:
            self.value = value
        else:
            dt = max(t_ms - self.last_ms, 0.0)
            weight = 1 - exp(-dt / self.time_constant_ms)
            self.value = self.value + weight * (value - self.value)
        self.last_ms = t_ms
        return self.value

    def reset(self) -> None:
        self.value = None
        self.last_ms = None


class MedianOfThree:
    """Drop one-frame glitches by reporting the median of the last three valid samples."""

    def __init__(self):
        self.window: list[float] = []

    def update(self, value: float | None) -> float | None:
        if value is None:
            return self.window[-1] if self.window else None
        self.window = (self.window + [value])[-3:]
        if len(self.window) < 3:
            return value
        return sorted(self.window)[1]


class RangeCalibrator:
    """Normalize a signal to 0 at its running minimum and 1 at its running maximum.

    The leg drop differs in scale between people and camera heights (0.40 to 0.77 for one
    team recording, 0.67 to 0.86 for another), so fixed thresholds do not transfer. The
    session feeds the smoothed drop through this calibrator; the counter then works on
    fractions of the observed seated-to-standing range. `update` returns `None` until
    the range reaches `min_range`, which happens during the first rise. The references
    can also be fixed from a calibration step with `set_references`.
    """

    def __init__(self, min_range: float = 0.15):
        if min_range <= 0:
            raise ValueError("min_range must be positive")
        self.min_range = min_range
        self.low: float | None = None
        self.high: float | None = None
        self.fixed = False

    def set_references(self, seated: float, standing: float) -> None:
        if standing - seated < self.min_range:
            raise ValueError("Standing reference must exceed the seated reference by min_range")
        self.low, self.high, self.fixed = seated, standing, True

    def update(self, value: float | None) -> float | None:
        if value is None:
            return None
        if not self.fixed:
            self.low = value if self.low is None else min(self.low, value)
            self.high = value if self.high is None else max(self.high, value)
        span = self.high - self.low
        if span < self.min_range:
            return None
        return (value - self.low) / span
