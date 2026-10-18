"""YOLO11n-pose through the ExecuTorch Python runtime with the XNNPACK delegate.

The `.pte` is produced by `just download-pose-model` (the Ultralytics export checked in
`experiments/yolo_pose_executorch.py`). The raw tensor path is: letterbox the RGB frame
to the square model input, scale to [0, 1], run `forward`, and decode the
`(1, 56, 8400)` output where each of the 8400 columns is one candidate with 4 box values
(centre x, centre y, width, height in input pixels), 1 person confidence, and 17 x
(x, y, confidence) keypoints in input pixels. `letterbox` and `decode_pose_output` are
pure NumPy so they can be tested without the runtime. Which of several detected people
is reported is decided by `subject.SubjectSelector`.
"""

from dataclasses import dataclass
from pathlib import Path
from time import perf_counter

import numpy as np

from .base import COCO_JOINTS, Keypoints, validate_rgb
from .subject import Candidate, Selection, SubjectSelector

DEFAULT_MODEL_PATH = Path("artifacts/yolo-pose/yolo11n-pose_executorch_model/model.pte")
RUNTIME = "executorch-xnnpack"
PAD_VALUE = 114


@dataclass(frozen=True)
class Letterbox:
    """How an image was placed in the square model input."""

    scale: float
    pad_left: int
    pad_top: int
    image_size: tuple[int, int]
    input_size: int


def letterbox_geometry(width: int, height: int, input_size: int = 640) -> Letterbox:
    """Scale and padding Ultralytics' `LetterBox(auto=False)` uses for this image size."""
    scale = min(input_size / height, input_size / width)
    new_width = round(width * scale)
    new_height = round(height * scale)
    left = round((input_size - new_width) / 2 - 0.1)
    top = round((input_size - new_height) / 2 - 0.1)
    return Letterbox(scale, left, top, (width, height), input_size)


def letterbox(rgb: np.ndarray, input_size: int = 640) -> tuple[np.ndarray, Letterbox]:
    """Resize with preserved aspect ratio and centre on a grey square, like Ultralytics."""
    import cv2

    height, width = rgb.shape[:2]
    box = letterbox_geometry(width, height, input_size)
    new_width = round(width * box.scale)
    new_height = round(height * box.scale)
    resized = rgb
    if (new_width, new_height) != (width, height):
        resized = cv2.resize(rgb, (new_width, new_height), interpolation=cv2.INTER_LINEAR)
    boxed = np.full((input_size, input_size, 3), PAD_VALUE, dtype=np.uint8)
    boxed[box.pad_top : box.pad_top + new_height, box.pad_left : box.pad_left + new_width] = resized
    return boxed, box


def _box_iou(box: np.ndarray, boxes: np.ndarray) -> np.ndarray:
    """IoU between one `(x1, y1, x2, y2)` box and an `(N, 4)` array of boxes."""
    x1 = np.maximum(box[0], boxes[:, 0])
    y1 = np.maximum(box[1], boxes[:, 1])
    x2 = np.minimum(box[2], boxes[:, 2])
    y2 = np.minimum(box[3], boxes[:, 3])
    overlap = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    area = (box[2] - box[0]) * (box[3] - box[1])
    areas = (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1])
    return overlap / np.maximum(area + areas - overlap, 1e-9)


def distinct_people(
    array: np.ndarray, confidence_threshold: float, iou_threshold: float = 0.7
) -> list[int]:
    """Column indices of distinct candidates above the threshold, most confident first."""
    scores = array[4]
    keep = np.flatnonzero(scores >= confidence_threshold)
    keep = keep[np.argsort(-scores[keep])]
    centres = array[:2, keep].T
    sizes = array[2:4, keep].T
    boxes = np.concatenate([centres - sizes / 2, centres + sizes / 2], axis=1)
    chosen: list[int] = []
    suppressed = np.zeros(len(keep), dtype=bool)
    for i in range(len(keep)):
        if suppressed[i]:
            continue
        chosen.append(int(keep[i]))
        suppressed |= _box_iou(boxes[i], boxes) > iou_threshold
    return chosen


@dataclass(frozen=True)
class Detection:
    """One person: normalized `(17, 3)` joints, normalized box, and confidence."""

    joints: np.ndarray
    box: tuple[float, float, float, float]
    confidence: float

    def candidate(self, index: int) -> Candidate:
        return Candidate(self.box, self.confidence, index)


def decode_pose_output(
    output: np.ndarray, box: Letterbox, confidence_threshold: float = 0.25
) -> list[Detection]:
    """Decode every distinct person above the threshold into normalized image space.

    The list is ordered by confidence; `SubjectSelector` picks the person to report.
    """
    array = np.asarray(output, dtype=np.float32)
    if array.ndim == 3:
        array = array[0]
    if array.ndim != 2 or array.shape[0] != 5 + 3 * len(COCO_JOINTS):
        raise ValueError(f"Expected a (56, N) pose output, got shape {tuple(array.shape)}")
    width, height = box.image_size
    detections = []
    for column in distinct_people(array, confidence_threshold):
        raw = array[5:, column].reshape(len(COCO_JOINTS), 3)
        joints = np.empty_like(raw)
        joints[:, 0] = (raw[:, 0] - box.pad_left) / box.scale / width
        joints[:, 1] = (raw[:, 1] - box.pad_top) / box.scale / height
        joints[:, 2] = raw[:, 2]
        np.clip(joints, 0.0, 1.0, out=joints)
        cx, cy, w, h = (float(v) for v in array[:4, column])
        x0 = min(max((cx - w / 2 - box.pad_left) / box.scale / width, 0.0), 1.0)
        x1 = min(max((cx + w / 2 - box.pad_left) / box.scale / width, 0.0), 1.0)
        y0 = min(max((cy - h / 2 - box.pad_top) / box.scale / height, 0.0), 1.0)
        y1 = min(max((cy + h / 2 - box.pad_top) / box.scale / height, 0.0), 1.0)
        confidence = min(float(array[4, column]), 1.0)
        detections.append(Detection(joints, (x0, y0, x1, y1), confidence))
    return detections


def select_subject(
    detections: list[Detection], selector: SubjectSelector
) -> tuple[Detection, Selection] | None:
    selection = selector.select([d.candidate(i) for i, d in enumerate(detections)])
    if selection is None:
        return None
    return detections[selection.candidate.index], selection


class ExecuTorchXnnpackBackend:
    """Pose backend over the exported YOLO11n-pose `.pte`."""

    runtime = RUNTIME

    def __init__(
        self,
        model_path: str | Path = DEFAULT_MODEL_PATH,
        *,
        input_size: int = 640,
        confidence_threshold: float = 0.25,
        model: str = "yolo11n-pose",
        roi: tuple[float, float, float, float] | None = None,
        lock_iou: float = 0.3,
        lost_frames: int = 10,
    ):
        path = Path(model_path)
        if not path.is_file():
            raise FileNotFoundError(
                f"Missing pose model {path}. Run just download-pose-model, or pass --model."
            )
        try:
            import torch
            from executorch.runtime import Runtime
        except ImportError as error:
            raise ImportError(
                "Install the pose runtime with uv sync --locked --extra pose"
            ) from error
        self._torch = torch
        self.model = model
        self.model_path = path
        self.input_size = input_size
        self.confidence_threshold = confidence_threshold
        self.selector = SubjectSelector(roi, lock_iou=lock_iou, lost_frames=lost_frames)
        self._program = Runtime.get().load_program(str(path))
        self._method = self._program.load_method("forward")

    def infer(self, rgb: np.ndarray) -> Keypoints | None:
        validate_rgb(rgb)
        boxed, box = letterbox(rgb, self.input_size)
        tensor = self._torch.from_numpy(
            np.ascontiguousarray(boxed.transpose(2, 0, 1), dtype=np.float32)[None] / 255.0
        )
        start = perf_counter()
        output = self._method.execute([tensor])[0]
        inference_ms = (perf_counter() - start) * 1000
        detections = decode_pose_output(output.numpy(), box, self.confidence_threshold)
        chosen = select_subject(detections, self.selector)
        if chosen is None:
            return None
        detection, selection = chosen
        return Keypoints(
            joints=tuple((float(x), float(y), float(c)) for x, y, c in detection.joints),
            image_size=box.image_size,
            inference_ms=inference_ms,
            runtime=self.runtime,
            model=self.model,
            person_confidence=detection.confidence,
            box=detection.box,
            candidates=selection.candidates,
            lock=selection.lock,
        )

    def close(self) -> None:
        """Release the program and forget the locked subject."""
        self.selector.reset()
        self._method = None
        self._program = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
