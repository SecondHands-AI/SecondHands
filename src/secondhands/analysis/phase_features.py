"""Fixed-size feature windows for the System 1 phase classifier. Pure functions, no I/O.

Each frame of `Keypoints` becomes six numbers: hip-midpoint y, knee-midpoint y,
ankle-midpoint y, shoulder-midpoint y, the leg drop (`angles.leg_drop`), and the torso
length. They pass through the same median-of-three and exponential smoothing
(`smoothing_ms`) that `session.py` applies to the leg drop, and are then normalised to
the session the way `session.py` normalises the leg drop: the seated reference is the
smoothed frame at the running leg-drop minimum and the standing reference the frame at
the running maximum. The leg drop becomes a fraction of that range (0 seated, 1
standing, the scale the counter's thresholds use) and the torso length a ratio to the
seated torso. The four vertical positions are body-relative heights in seated-torso
units: hip above the ankle midpoint, knee below the hip, ankle below the knee, and
shoulder above the hip. They need no second reference frame, so a walk-in before the
test cannot offset them, and they keep the absolute scale that the running range hides
during the first rise. Until the range reaches `min_range` the span is floored, so the
first seated frames come out near zero rather than exploding.

A window is the last `WINDOW` sampled frames, taking every `stride`-th frame so that 30
samples at stride 2 cover about one second of a 60 fps recording, flattened oldest first
into `WINDOW * len(FEATURES)` floats. Frames without confident hips and knees, or without
a person, are written as the sentinel `INVALID_FRAME` (all minus one; a torso ratio can
never be negative, so the sentinel is unambiguous). When fewer frames exist than the
window needs, the earliest frame is repeated.
"""

from collections import deque
from math import hypot
from typing import Any

import numpy as np

from secondhands.perception.base import Keypoints

from .angles import (
    DEFAULT_MIN_CONFIDENCE,
    MIN_TORSO_LENGTH,
    ExponentialSmoother,
    MedianOfThree,
    _mid,
    _points,
)

FEATURES: tuple[str, ...] = ("hip_y", "knee_y", "ankle_y", "shoulder_y", "leg_drop", "torso")
CLASSES: tuple[str, ...] = ("seated", "rising", "standing", "sitting", "invalid")
WINDOW = 30
DEFAULT_STRIDE = 2
DEFAULT_SMOOTHING_MS = 120.0
WINDOW_SIZE = WINDOW * len(FEATURES)
INVALID_FRAME: tuple[float, ...] = (-1.0,) * len(FEATURES)
MIN_RANGE = 0.15
LEG_DROP = FEATURES.index("leg_drop")

RawFrame = tuple[float, float, float | None, float, float, float]


def frame_features(
    keypoints: Keypoints | None, min_confidence: float = DEFAULT_MIN_CONFIDENCE
) -> RawFrame | None:
    """Raw per-frame features in `FEATURES` order, or `None` without hips and a knee.

    Vertical positions are image-normalised y values (0 at the top). The ankle entry is
    `None` when neither ankle is confident; the smoother then holds the last ankle seen.
    """
    if keypoints is None:
        return None
    p = _points(keypoints, min_confidence)
    hips = _mid(p["left_hip"], p["right_hip"])
    shoulders = _mid(p["left_shoulder"], p["right_shoulder"])
    knees = [point for point in (p["left_knee"], p["right_knee"]) if point is not None]
    if hips is None or shoulders is None or not knees:
        return None
    torso = hypot(shoulders[0] - hips[0], shoulders[1] - hips[1])
    if torso < MIN_TORSO_LENGTH:
        return None
    knee_y = sum(point[1] for point in knees) / len(knees)
    ankles = [point for point in (p["left_ankle"], p["right_ankle"]) if point is not None]
    ankle_y = sum(point[1] for point in ankles) / len(ankles) if ankles else None
    return (hips[1], knee_y, ankle_y, shoulders[1], (knee_y - hips[1]) / torso, torso)


class FeatureSmoother:
    """Median-of-three plus exponential smoothing per feature, as `session.py` does.

    `update(raw, t_ms)` returns the smoothed six-vector, or `None` for a missing frame;
    the state is kept across missing frames so tracking resumes where it left off.
    """

    def __init__(self, smoothing_ms: float = DEFAULT_SMOOTHING_MS):
        self._median = [MedianOfThree() for _ in FEATURES]
        self._smooth = [ExponentialSmoother(smoothing_ms) for _ in FEATURES]

    def update(self, raw: RawFrame | None, t_ms: float) -> tuple[float, ...] | None:
        if raw is None:
            return None
        values = []
        for index, value in enumerate(raw):
            smoothed = self._smooth[index].update(self._median[index].update(value), t_ms)
            values.append(smoothed)
        if values[2] is None:
            values[2] = values[1]  # No ankle seen yet: repeat the knee height.
        return tuple(float(v) for v in values)


class WindowNormalizer:
    """Seated and standing references learned from the running leg-drop range.

    `update(frame)` takes a smoothed six-vector and returns the normalised one, or
    `INVALID_FRAME` for a missing frame. `set_references(seated, standing)` fixes the
    references from a first pass or a calibration step; `references()` returns them.
    """

    def __init__(self, min_range: float = MIN_RANGE):
        if min_range <= 0:
            raise ValueError("min_range must be positive")
        self.min_range = min_range
        self.seated: tuple[float, ...] | None = None
        self.standing: tuple[float, ...] | None = None
        self.fixed = False

    def set_references(self, seated: tuple[float, ...], standing: tuple[float, ...]) -> None:
        if len(seated) != len(FEATURES) or len(standing) != len(FEATURES):
            raise ValueError("References need one value per feature")
        self.seated, self.standing, self.fixed = tuple(seated), tuple(standing), True

    def references(self) -> dict[str, list[float]] | None:
        if self.seated is None or self.standing is None:
            return None
        return {"seated": list(self.seated), "standing": list(self.standing)}

    @property
    def calibrated(self) -> bool:
        return (
            self.seated is not None
            and self.standing is not None
            and self.standing[LEG_DROP] - self.seated[LEG_DROP] >= self.min_range
        )

    def update(self, frame: tuple[float, ...] | None) -> tuple[float, ...]:
        if frame is None:
            return INVALID_FRAME
        if not self.fixed:
            if self.seated is None or frame[LEG_DROP] < self.seated[LEG_DROP]:
                self.seated = frame
            if self.standing is None or frame[LEG_DROP] > self.standing[LEG_DROP]:
                self.standing = frame
        assert self.seated is not None and self.standing is not None
        span = max(self.standing[LEG_DROP] - self.seated[LEG_DROP], self.min_range)
        torso_ref = max(self.seated[5], MIN_TORSO_LENGTH)
        hip_y, knee_y, ankle_y, shoulder_y = frame[0], frame[1], frame[2], frame[3]
        return (
            (ankle_y - hip_y) / torso_ref,
            (knee_y - hip_y) / torso_ref,
            (ankle_y - knee_y) / torso_ref,
            (hip_y - shoulder_y) / torso_ref,
            (frame[LEG_DROP] - self.seated[LEG_DROP]) / span,
            frame[5] / torso_ref,
        )


def flatten_window(frames: list[tuple[float, ...]], window: int = WINDOW) -> np.ndarray:
    """Pad by repeating the first frame, keep the last `window`, flatten oldest first."""
    if not frames:
        raise ValueError("At least one frame is needed")
    frames = frames[-window:]
    padded = [frames[0]] * (window - len(frames)) + frames
    return np.asarray(padded, dtype=np.float32).reshape(-1)


class PhaseWindowBuilder:
    """Turn a stream of `Keypoints` into the classifier's input vector, frame by frame.

    `push(keypoints, t_ms)` returns the flattened window ending at this frame: every
    `stride`-th frame of the last `window * stride` frames, smoothed and normalised.
    `valid` says whether the latest frame had usable hips and knees.
    """

    def __init__(
        self,
        window: int = WINDOW,
        stride: int = DEFAULT_STRIDE,
        normalizer: WindowNormalizer | None = None,
        smoothing_ms: float = DEFAULT_SMOOTHING_MS,
        min_confidence: float = DEFAULT_MIN_CONFIDENCE,
    ):
        if window <= 0 or stride <= 0:
            raise ValueError("window and stride must be positive")
        self.window = window
        self.stride = stride
        self.smoother = FeatureSmoother(smoothing_ms)
        self.normalizer = normalizer or WindowNormalizer()
        self.min_confidence = min_confidence
        self._frames: deque[tuple[float, ...]] = deque(maxlen=window * stride)
        self.valid = False

    def push(self, keypoints: Keypoints | None, t_ms: float) -> np.ndarray:
        raw = frame_features(keypoints, self.min_confidence)
        self.valid = raw is not None
        self._frames.append(self.normalizer.update(self.smoother.update(raw, t_ms)))
        frames = list(self._frames)
        sampled = frames[::-1][:: self.stride][::-1]
        return flatten_window(sampled, self.window)


def describe(stride: int = DEFAULT_STRIDE, window: int = WINDOW) -> dict[str, Any]:
    """The feature layout, for the model's metadata file."""
    return {
        "features": list(FEATURES),
        "classes": list(CLASSES),
        "window": window,
        "stride": stride,
        "input_size": window * len(FEATURES),
        "invalid_frame": list(INVALID_FRAME),
        "smoothing_ms": DEFAULT_SMOOTHING_MS,
        "normalisation": (
            "Median-of-three and exponential smoothing per feature; hip above ankle, knee "
            "below hip, ankle below knee, and shoulder above hip in seated-torso units; "
            "leg drop as a fraction of the seated-to-standing range; torso length relative "
            "to the seated torso; references at the running leg-drop minimum and maximum, "
            f"span floored at min_range {MIN_RANGE}."
        ),
    }
