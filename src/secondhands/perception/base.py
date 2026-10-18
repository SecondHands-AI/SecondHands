"""Perception interface shared by every pose backend.

`Keypoints` is the only type that crosses from perception into analysis. Joint order is
COCO-17; coordinates are normalized to the image with the origin at the top-left corner,
and every joint carries a confidence in [0, 1].
"""

from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

import numpy as np

COCO_JOINTS: tuple[str, ...] = (
    "nose",
    "left_eye",
    "right_eye",
    "left_ear",
    "right_ear",
    "left_shoulder",
    "right_shoulder",
    "left_elbow",
    "right_elbow",
    "left_wrist",
    "right_wrist",
    "left_hip",
    "right_hip",
    "left_knee",
    "right_knee",
    "left_ankle",
    "right_ankle",
)

JOINT_INDEX: dict[str, int] = {name: index for index, name in enumerate(COCO_JOINTS)}

BACKEND_NAMES: tuple[str, ...] = ("executorch-xnnpack", "mediapipe", "executorch-qnn-rtmpose")


@dataclass(frozen=True)
class Keypoints:
    """One person's pose in one frame.

    `joints` holds 17 `(x, y, confidence)` triples in COCO order, with `x` and `y`
    normalized to `[0, 1]` over the image width and height. `image_size` is
    `(width, height)` in pixels. `inference_ms` is the model forward time only.
    `box` is the chosen person's `(x0, y0, x1, y1)` in normalized coordinates,
    `candidates` the number of people considered, and `lock` how the subject selector
    chose this person (`acquired`, `held`, or `reacquired`; see `subject.py`).
    """

    joints: tuple[tuple[float, float, float], ...]
    image_size: tuple[int, int]
    inference_ms: float
    runtime: str
    model: str
    person_confidence: float
    box: tuple[float, float, float, float] | None = None
    candidates: int = 1
    lock: str = "acquired"

    def __post_init__(self):
        if len(self.joints) != len(COCO_JOINTS):
            raise ValueError(f"Expected {len(COCO_JOINTS)} joints, got {len(self.joints)}")
        for x, y, confidence in self.joints:
            if not (0 <= x <= 1 and 0 <= y <= 1 and 0 <= confidence <= 1):
                raise ValueError("Joint coordinates and confidences must lie in [0, 1]")
        width, height = self.image_size
        if width <= 0 or height <= 0:
            raise ValueError("Image size must be positive")
        if not 0 <= self.person_confidence <= 1:
            raise ValueError("Person confidence must lie in [0, 1]")

    def joint(self, name: str) -> tuple[float, float, float]:
        """Return the `(x, y, confidence)` triple for a COCO joint name."""
        return self.joints[JOINT_INDEX[name]]

    def to_dict(self) -> dict[str, Any]:
        """Serialize for one JSON line; `from_dict` reverses it."""
        return {
            "keypoints": [[round(x, 5), round(y, 5), round(c, 4)] for x, y, c in self.joints],
            "image_size": list(self.image_size),
            "inference_ms": round(self.inference_ms, 2),
            "runtime": self.runtime,
            "model": self.model,
            "person_confidence": round(self.person_confidence, 4),
            "box": [round(v, 4) for v in self.box] if self.box is not None else None,
            "candidates": self.candidates,
            "lock": self.lock,
        }

    @classmethod
    def from_dict(cls, record: dict[str, Any]) -> "Keypoints":
        return cls(
            joints=tuple((float(x), float(y), float(c)) for x, y, c in record["keypoints"]),
            image_size=(int(record["image_size"][0]), int(record["image_size"][1])),
            inference_ms=float(record.get("inference_ms", 0.0)),
            runtime=str(record.get("runtime", "unknown")),
            model=str(record.get("model", "unknown")),
            person_confidence=float(record.get("person_confidence", 1.0)),
            box=tuple(float(v) for v in record["box"]) if record.get("box") else None,
            candidates=int(record.get("candidates", 1)),
            lock=str(record.get("lock", "acquired")),
        )


@runtime_checkable
class PoseBackend(Protocol):
    """A pose estimator over one unmirrored uint8 RGB frame."""

    runtime: str
    model: str

    def infer(self, rgb: np.ndarray) -> Keypoints | None:
        """Return the most confident person, or `None` when no person is detected."""
        ...

    def close(self) -> None:
        """Release model resources."""
        ...


def validate_rgb(rgb: np.ndarray) -> None:
    if (
        not isinstance(rgb, np.ndarray)
        or rgb.ndim != 3
        or rgb.shape[2] != 3
        or rgb.dtype != np.uint8
        or not rgb.size
    ):
        raise ValueError("Expected a nonempty uint8 RGB image with three channels")


def load_backend(name: str, **options: Any) -> PoseBackend:
    """Construct a backend by name. Model libraries are imported only here, lazily.

    Every backend accepts `roi`, `lock_iou`, and `lost_frames` for the subject selector.
    """
    if name == "executorch-xnnpack":
        from .executorch_xnnpack import ExecuTorchXnnpackBackend

        return ExecuTorchXnnpackBackend(**options)
    if name == "mediapipe":
        from .mediapipe_pose import MediaPipePoseBackend

        return MediaPipePoseBackend(**options)
    if name == "executorch-qnn-rtmpose":
        from .executorch_qnn_rtmpose import QnnRtmposeBackend

        return QnnRtmposeBackend(**options)
    raise ValueError(f"Unknown pose backend {name!r}; choose one of {', '.join(BACKEND_NAMES)}")
