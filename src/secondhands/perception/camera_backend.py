"""Real camera capture plus MediaPipe pose inference on one worker thread."""

import os
from contextlib import ExitStack
from time import monotonic_ns, perf_counter_ns

from secondhands.capture.camera import Camera

from .base import Frame, PoseBackend
from .mediapipe_pose import RUNTIME, MediaPipePose

PREVIEW_WIDTH = 640
JPEG_QUALITY = 75


def make_pose(model_path=None):
    backend = os.environ.get("SECONDHANDS_POSE_BACKEND", "mediapipe")
    if backend == "mediapipe":
        return MediaPipePose(model_path)
    if backend == "executorch":
        from .executorch_pose import ExecuTorchPose

        return ExecuTorchPose(model_path)
    raise ValueError("SECONDHANDS_POSE_BACKEND must be mediapipe or executorch")


class CameraPoseBackend(PoseBackend):
    """Owns the camera and the pose model; ``frame`` reads, infers and encodes one frame.

    ``captured_ms`` is taken from the monotonic clock immediately after the camera read, before
    inference, so timing never depends on processing or transport time.
    """

    source = "camera"

    def __init__(self, model_path=None, pose_factory=None):
        """``pose_factory`` returns an object with ``infer(rgb, timestamp_ms)``, ``close()``,
        ``runtime`` and ``model``; the default is the MediaPipe fallback."""
        self.stack = ExitStack()
        self.model_path = model_path
        self.pose_factory = pose_factory or (lambda: make_pose(self.model_path))
        self.runtime = RUNTIME
        self.model = "pose_landmarker (not loaded)"
        self.last_timestamp = -1
        self.frame_id = 0
        self.camera = None
        self.pose = None

    def open(self, camera_index):
        start = perf_counter_ns()
        try:
            self.pose = self.pose_factory()
            self.stack.callback(self.pose.close)
            self.model = getattr(self.pose, "model", self.model)
            self.runtime = getattr(self.pose, "runtime", self.runtime)
            details = getattr(self.pose, "provenance", {})
            self.provenance = {key: value for key, value in details.items() if key != "path"}
            if hasattr(self.pose, "model_sha256"):
                self.provenance["sha256"] = self.pose.model_sha256
            load_ms = (perf_counter_ns() - start) / 1e6
            self.camera = self.stack.enter_context(Camera(camera_index))
            return load_ms
        except BaseException:
            self.stack.close()
            raise

    def now_ms(self):
        return monotonic_ns() // 1_000_000

    def frame(self):
        import cv2

        rgb = self.camera.read()
        captured_ms = max(self.now_ms(), self.last_timestamp + 1)
        self.last_timestamp = captured_ms
        self.frame_id += 1
        height, width = rgb.shape[:2]
        if width > PREVIEW_WIDTH:
            rgb = cv2.resize(rgb, (PREVIEW_WIDTH, round(height * PREVIEW_WIDTH / width)))
            height, width = rgb.shape[:2]
        keypoints, inference_ms = self.pose.infer(rgb, timestamp_ms=captured_ms)
        ok, encoded = cv2.imencode(
            ".jpg", cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY]
        )
        if not ok:
            raise RuntimeError("Preview encoding failed")
        return Frame(
            frame_id=self.frame_id,
            captured_ms=captured_ms,
            keypoints=keypoints,
            width=int(width),
            height=int(height),
            inference_ms=inference_ms,
            jpeg=encoded.tobytes(),
        )

    def close(self):
        self.stack.close()
        self.camera = None
        self.pose = None
