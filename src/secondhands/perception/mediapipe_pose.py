"""MediaPipe Pose Landmarker fallback mapped onto the 17 COCO joints.

MediaPipe reports 33 landmarks; the COCO joints are a subset. The backend needs the
`pose_landmarker` task bundle, which `secondhands.recognition download-models` does not
fetch, so a missing bundle raises a clear error instead of downloading anything.
"""

from pathlib import Path
from time import perf_counter

import numpy as np

from .base import Keypoints, validate_rgb
from .subject import Candidate, SubjectSelector

DEFAULT_BUNDLE = Path("artifacts/mediapipe/pose_landmarker_lite.task")
BUNDLE_URL = (
    "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/"
    "float16/1/pose_landmarker_lite.task"
)
# COCO joint index -> MediaPipe landmark index.
MEDIAPIPE_TO_COCO: tuple[int, ...] = (0, 2, 5, 7, 8, 11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28)


def landmarks_to_joints(landmarks) -> tuple[tuple[float, float, float], ...]:
    """Map 33 normalized landmarks (with `.x`, `.y`, `.visibility`) to COCO order."""
    if len(landmarks) < 33:
        raise ValueError("Expected 33 MediaPipe pose landmarks")
    joints = []
    for index in MEDIAPIPE_TO_COCO:
        landmark = landmarks[index]
        visibility = getattr(landmark, "visibility", None)
        confidence = 1.0 if visibility is None else float(visibility)
        joints.append(
            (
                float(min(max(landmark.x, 0.0), 1.0)),
                float(min(max(landmark.y, 0.0), 1.0)),
                float(min(max(confidence, 0.0), 1.0)),
            )
        )
    return tuple(joints)


def joints_box(joints) -> tuple[float, float, float, float]:
    """Bounding box of the visible joints, in normalized coordinates."""
    visible = [(x, y) for x, y, c in joints if c >= 0.5] or [(x, y) for x, y, _ in joints]
    xs = [x for x, _ in visible]
    ys = [y for _, y in visible]
    return (min(xs), min(ys), max(xs), max(ys))


class MediaPipePoseBackend:
    runtime = "mediapipe"
    model = "pose_landmarker_lite"

    def __init__(
        self,
        bundle_path: str | Path = DEFAULT_BUNDLE,
        *,
        roi: tuple[float, float, float, float] | None = None,
        lock_iou: float = 0.3,
        lost_frames: int = 10,
        max_people: int = 4,
    ):
        self.selector = SubjectSelector(roi, lock_iou=lock_iou, lost_frames=lost_frames)
        path = Path(bundle_path)
        if not path.is_file():
            raise FileNotFoundError(
                f"Missing MediaPipe pose bundle {path}. Download it from {BUNDLE_URL} "
                "and pass its path, or use the executorch-xnnpack backend."
            )
        try:
            import mediapipe as mp
        except ImportError as error:
            raise ImportError("Install MediaPipe with uv sync --locked --extra vision") from error
        self._mp = mp
        self._landmarker = mp.tasks.vision.PoseLandmarker.create_from_options(
            mp.tasks.vision.PoseLandmarkerOptions(
                base_options=mp.tasks.BaseOptions(model_asset_path=str(path)),
                running_mode=mp.tasks.vision.RunningMode.IMAGE,
                num_poses=max_people,
            )
        )

    def infer(self, rgb: np.ndarray) -> Keypoints | None:
        validate_rgb(rgb)
        image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
        start = perf_counter()
        result = self._landmarker.detect(image)
        inference_ms = (perf_counter() - start) * 1000
        people = [landmarks_to_joints(landmarks) for landmarks in result.pose_landmarks]
        candidates = [
            Candidate(joints_box(joints), float(np.mean([c for _, _, c in joints])), index)
            for index, joints in enumerate(people)
        ]
        selection = self.selector.select(candidates)
        if selection is None:
            return None
        chosen = selection.candidate
        height, width = rgb.shape[:2]
        return Keypoints(
            joints=people[chosen.index],
            image_size=(width, height),
            inference_ms=inference_ms,
            runtime=self.runtime,
            model=self.model,
            person_confidence=chosen.confidence,
            box=chosen.box,
            candidates=selection.candidates,
            lock=selection.lock,
        )

    def close(self) -> None:
        self.selector.reset()
        self._landmarker.close()
