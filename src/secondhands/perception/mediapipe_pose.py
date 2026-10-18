"""MediaPipe Pose Landmarker fallback backend. Not ExecuTorch; labelled as such."""

import hashlib
from contextlib import ExitStack
from pathlib import Path
from time import perf_counter_ns

from .assets import DOWNLOAD_COMMAND, pose_model_path
from .base import MEDIAPIPE_TO_COCO

RUNTIME = "mediapipe-cpu-fallback"


class MediaPipePose:
    """Video-mode landmarker returning COCO-17 only when exactly one person is detected."""

    def __init__(self, model_path: Path | None = None, *, min_confidence: float = 0.5):
        path = Path(model_path) if model_path else pose_model_path()
        if path is None or not path.is_file():
            raise FileNotFoundError(
                f"Missing MediaPipe Pose model. Run `{DOWNLOAD_COMMAND}` or set "
                "SECONDHANDS_POSE_MODEL to a pose_landmarker .task bundle."
            )
        import mediapipe as mp

        self._mp = mp
        self._timestamp = -1
        self._stack = ExitStack()
        self.model_sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
        self.model = f"{path.stem} (MediaPipe CPU, sha256 {self.model_sha256[:12]})"
        self.runtime = RUNTIME
        vision = mp.tasks.vision
        self._landmarker = self._stack.enter_context(
            vision.PoseLandmarker.create_from_options(
                vision.PoseLandmarkerOptions(
                    base_options=mp.tasks.BaseOptions(model_asset_path=str(path)),
                    running_mode=vision.RunningMode.VIDEO,
                    num_poses=2,
                    min_pose_detection_confidence=min_confidence,
                    min_pose_presence_confidence=min_confidence,
                    min_tracking_confidence=min_confidence,
                    output_segmentation_masks=False,
                )
            )
        )

    def infer(self, rgb, *, timestamp_ms: int):
        """Return (keypoints or None, inference_ms). Timestamps must strictly increase."""
        import numpy as np

        if rgb.ndim != 3 or rgb.shape[2] != 3 or rgb.dtype != np.uint8 or not rgb.size:
            raise ValueError("Expected a nonempty uint8 RGB image with three channels")
        if timestamp_ms <= self._timestamp:
            raise ValueError("Video timestamps must strictly increase")
        image = self._mp.Image(
            image_format=self._mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb)
        )
        start = perf_counter_ns()
        result = self._landmarker.detect_for_video(image, timestamp_ms)
        inference_ms = (perf_counter_ns() - start) / 1e6
        self._timestamp = timestamp_ms
        if len(result.pose_landmarks) != 1:
            return None, inference_ms
        return landmarks_to_coco(result.pose_landmarks[0]), inference_ms

    def close(self):
        self._stack.close()


def landmarks_to_coco(landmarks):
    """Map 33 normalized MediaPipe landmarks to 17 COCO [x, y, confidence] entries.

    Confidence is the smaller of visibility and presence when both are reported, clamped to
    [0, 1]. Points outside the image keep their coordinates but get zero confidence so the
    analysis treats them as unavailable.
    """
    keypoints = []
    for index in MEDIAPIPE_TO_COCO:
        point = landmarks[index]
        x, y = float(point.x), float(point.y)
        scores = [
            float(value)
            for value in (getattr(point, "visibility", None), getattr(point, "presence", None))
            if value is not None
        ]
        confidence = min(scores) if scores else 1.0
        confidence = min(1.0, max(0.0, confidence))
        if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
            confidence = 0.0
        keypoints.append([x, y, confidence])
    return keypoints
