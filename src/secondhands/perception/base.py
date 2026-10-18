"""The only perception types that analysis may depend on."""

from dataclasses import dataclass
from math import isfinite

COCO_JOINTS = (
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
JOINT_INDEX = {name: index for index, name in enumerate(COCO_JOINTS)}

# MediaPipe Pose Landmarker (33 landmarks) to COCO-17, matching docs/live.html.
MEDIAPIPE_TO_COCO = (0, 2, 5, 7, 8, 11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28)


def check_keypoints(keypoints):
    """Return a plain list of 17 [x, y, confidence] lists, or raise ValueError."""
    if len(keypoints) != len(COCO_JOINTS):
        raise ValueError("Expected 17 keypoints")
    cleaned = []
    for joint in keypoints:
        if len(joint) != 3:
            raise ValueError("Each keypoint needs x, y and confidence")
        values = []
        for value in joint:
            if isinstance(value, bool) or not isinstance(value, int | float) or not isfinite(value):
                raise ValueError("Keypoint values must be finite numbers")
            values.append(float(value))
        if not 0.0 <= values[2] <= 1.0:
            raise ValueError("Keypoint confidence must be between 0 and 1")
        cleaned.append(values)
    return cleaned


@dataclass(frozen=True)
class Frame:
    """One captured frame after pose inference. Times are milliseconds on the capture clock."""

    frame_id: int
    captured_ms: int
    keypoints: list[list[float]] | None
    width: int
    height: int
    inference_ms: float
    jpeg: bytes | None = None


class PoseBackend:
    """Interface implemented by the camera and replay backends.

    All methods run on the worker thread except ``now_ms``, ``runtime``, ``model`` and
    ``set_stage``, which are cheap and called from the event loop.
    """

    runtime = "unimplemented"
    model = "unimplemented"
    source = "camera"

    def open(self, camera_index: int) -> float:
        raise NotImplementedError

    def frame(self) -> Frame:
        raise NotImplementedError

    def now_ms(self) -> int:
        raise NotImplementedError

    def set_stage(self, stage: str, since_ms: int | None = None) -> None:
        """Replay uses the setup stage to present the matching synthetic pose."""

    def close(self) -> None:
        raise NotImplementedError
