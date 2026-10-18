"""Optional YOLO11n-pose backend through the ExecuTorch Python runtime on the XNNPACK CPU delegate.

The class mirrors ``MediaPipePose``: ``__init__(model_path=None)``, ``infer(rgb,
timestamp_ms=None)`` returning ``(keypoints or None, inference_ms)``, ``close()``, and ``model`` /
``runtime`` strings.
``torch`` and ``executorch`` are imported only inside ``__init__``, so installs without them still
use the MediaPipe or replay backends. The decoding helpers below are plain NumPy and are unit
tested on synthetic tensors; they do not need the runtime.

Model acquisition stays explicit: ``just smoke-yolo-pose-executorch`` (``experiments/
yolo_pose_executorch.py``) exports ``artifacts/yolo-pose/yolo11n-pose_executorch_model/model.pte``.
Nothing here downloads or exports anything, and nothing here falls back to another runtime.

Output contract of the Ultralytics export (one ``(1, 56, N)`` tensor, ``N`` anchors, 8400 at 640
pixels): rows 0-3 are the person box centre x, centre y, width, height in input pixels; row 4 is
the person confidence; rows 5-55 are 17 COCO joints as x, y, confidence in input pixels. Ultralytics
already applies the sigmoid to confidences inside the exported graph.
"""

import hashlib
import os
from pathlib import Path
from time import perf_counter_ns

from .base import COCO_JOINTS

RUNTIME = "executorch-xnnpack-cpu"
RUNTIME_WITHOUT_DELEGATE = "executorch-portable-cpu"
DEFAULT_MODEL_PATH = Path("artifacts/yolo-pose/yolo11n-pose_executorch_model/model.pte")
EXPORT_COMMAND = "just smoke-yolo-pose-executorch"
ENV_MODEL_PATH = "SECONDHANDS_POSE_MODEL"
DEFAULT_INPUT_SIZE = 640
PAD_VALUE = 114  # Ultralytics letterbox fill.
OUTPUT_ROWS = 4 + 1 + 3 * len(COCO_JOINTS)  # 56
XNNPACK_DELEGATE_ID = b"XnnpackBackend"


class ExecuTorchPose:
    """YOLO11n-pose through ExecuTorch; returns COCO-17 keypoints for exactly one person.

    When several people survive the confidence filter and non-maximum suppression the backend
    abstains (returns ``None``) instead of guessing, unless ``on_multiple="most_confident"``.
    """

    def __init__(
        self,
        model_path=None,
        *,
        min_confidence: float = 0.5,
        iou_threshold: float = 0.7,
        on_multiple: str = "abstain",
        input_size: int | None = None,
    ):
        if on_multiple not in ("abstain", "most_confident"):
            raise ValueError("on_multiple must be 'abstain' or 'most_confident'")
        path = resolve_model_path(model_path)
        self.path = path
        self.min_confidence = float(min_confidence)
        self.iou_threshold = float(iou_threshold)
        self.on_multiple = on_multiple
        self.last_result = {"people": 0, "reason": "no inference yet"}

        try:
            import torch
            from executorch.runtime import Runtime
        except ImportError as error:
            raise RuntimeError(
                "The ExecuTorch pose backend needs the `torch` and `executorch` packages, which "
                f"are not installed in this environment ({error}). Install them in a separate "
                "environment or use the MediaPipe or replay backends."
            ) from error
        self._torch = torch

        data = path.read_bytes()
        sha256 = hashlib.sha256(data).hexdigest()
        delegate_found = XNNPACK_DELEGATE_ID in data
        self._program = Runtime.get().load_program(str(path))
        self._method = self._program.load_method("forward")
        size = int(input_size or metadata_input_size(path) or DEFAULT_INPUT_SIZE)
        self.input_size = size
        self.runtime = RUNTIME if delegate_found else RUNTIME_WITHOUT_DELEGATE
        name = model_name(path)
        self.provenance = {
            "model_name": name,
            "path": path.as_posix(),
            "bytes": len(data),
            "sha256": sha256,
            "input_size": size,
            "xnnpack_delegate_found": delegate_found,
            "executorch_version": package_version("executorch"),
            "torch_version": package_version("torch"),
            "export_command": EXPORT_COMMAND,
        }
        delegate = "XNNPACK" if delegate_found else "no XNNPACK delegate found"
        self.model = f"{name} (ExecuTorch {delegate}, fp32, sha256 {sha256[:12]})"

    def infer(self, rgb, *, timestamp_ms=None):
        """Return (17 [x, y, confidence] lists in normalized original-image coordinates, or None).

        ``timestamp_ms`` is accepted for interface parity with MediaPipe and otherwise unused.
        Coordinates may lie outside [0, 1] for joints the model places off the image; those joints
        keep their coordinates and get confidence 0 so quality gating can see them.
        """
        import numpy as np

        if (
            not isinstance(rgb, np.ndarray)
            or rgb.ndim != 3
            or rgb.shape[2] != 3
            or rgb.dtype != np.uint8
            or not rgb.size
        ):
            raise ValueError("Expected a nonempty uint8 RGB image with three channels")
        height, width = rgb.shape[:2]
        boxed, geometry = letterbox(rgb, self.input_size)
        tensor = self._torch.from_numpy(to_input_tensor(boxed))
        start = perf_counter_ns()
        outputs = self._method.execute([tensor])
        inference_ms = (perf_counter_ns() - start) / 1e6
        if not outputs:
            raise RuntimeError("ExecuTorch returned no outputs")
        raw = outputs[0]
        raw = raw.detach().cpu().numpy() if hasattr(raw, "detach") else np.asarray(raw)
        keypoints, self.last_result = select_person(
            raw,
            geometry,
            (width, height),
            min_confidence=self.min_confidence,
            iou_threshold=self.iou_threshold,
            on_multiple=self.on_multiple,
        )
        return keypoints, inference_ms

    def close(self):
        self._method = None
        self._program = None


# ---------------------------------------------------------------- model location and provenance


def resolve_model_path(model_path=None):
    """Return the explicit, environment-configured, or default `.pte` path, or raise clearly."""
    if model_path:
        path, origin = Path(model_path), "argument"
    elif os.environ.get(ENV_MODEL_PATH):
        path, origin = Path(os.environ[ENV_MODEL_PATH]), f"{ENV_MODEL_PATH} environment variable"
    else:
        path, origin = DEFAULT_MODEL_PATH, "default location"
    if not path.is_file():
        raise FileNotFoundError(
            f"Missing ExecuTorch pose model at {path.as_posix()} ({origin}). Run "
            f"`{EXPORT_COMMAND}` to export YOLO11n-pose to {DEFAULT_MODEL_PATH.as_posix()}, or set "
            f"{ENV_MODEL_PATH} to an exported .pte file. Nothing is downloaded automatically."
        )
    if path.suffix.lower() != ".pte":
        raise ValueError(
            f"{path.as_posix()} is not a .pte file. {ENV_MODEL_PATH} must point to an ExecuTorch "
            "program for this backend, or to a MediaPipe .task bundle for the MediaPipe backend; "
            "the two backends cannot share one path."
        )
    return path


def model_name(path):
    """`yolo11n-pose_executorch_model/model.pte` -> `yolo11n-pose`; otherwise the file stem."""
    path = Path(path)
    parent = path.parent.name
    if parent.endswith("_executorch_model"):
        return parent[: -len("_executorch_model")]
    return path.stem


def metadata_input_size(path):
    """Read `imgsz` from the Ultralytics `metadata.yaml` beside the .pte, or return None.

    The file is tiny and flat, so it is parsed with string handling rather than a YAML dependency.
    Accepted forms: ``imgsz: 640``, ``imgsz: [640, 640]``, or a two-line ``- 640`` list.
    """
    metadata = Path(path).parent / "metadata.yaml"
    if not metadata.is_file():
        return None
    try:
        lines = metadata.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return None
    for index, line in enumerate(lines):
        key, _, rest = line.partition(":")
        if key.strip() != "imgsz":
            continue
        values = rest.strip().strip("[]").replace(",", " ").split()
        if not values:
            for following in lines[index + 1 : index + 3]:
                following = following.strip()
                if following.startswith("-"):
                    values.append(following[1:].strip())
        sizes = []
        for value in values:
            try:
                sizes.append(int(float(value)))
            except ValueError:
                return None
        if not sizes or any(size <= 0 for size in sizes) or len(set(sizes)) != 1:
            return None
        return sizes[0]
    return None


def package_version(name):
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version(name)
    except PackageNotFoundError:
        return None


# ------------------------------------------------------------------------------ preprocessing


def letterbox_geometry(width, height, size):
    """Return (scale, pad_left, pad_top, resized_w, resized_h) for Ultralytics' square letterbox.

    Matches ``ultralytics.data.augment.LetterBox((size, size), auto=False)``: uniform scale so
    the longer side fits, round the resized size, centre with the same ``round(pad -/+ 0.1)``
    split used upstream.
    """
    if width <= 0 or height <= 0 or size <= 0:
        raise ValueError("Image and model sizes must be positive")
    scale = min(size / height, size / width)
    resized_w, resized_h = round(width * scale), round(height * scale)
    pad_w, pad_h = (size - resized_w) / 2, (size - resized_h) / 2
    pad_left, pad_top = round(pad_w - 0.1), round(pad_h - 0.1)
    return scale, pad_left, pad_top, resized_w, resized_h


def letterbox(rgb, size):
    """Resize and pad a uint8 HxWx3 image to size x size; return (image, geometry)."""
    import numpy as np

    height, width = rgb.shape[:2]
    geometry = letterbox_geometry(width, height, size)
    scale, pad_left, pad_top, resized_w, resized_h = geometry
    if (resized_w, resized_h) != (width, height):
        try:
            import cv2
        except ImportError as error:
            raise RuntimeError(
                "Letterboxing needs OpenCV (`opencv-contrib-python`, the `vision` extra) to resize "
                f"{width}x{height} to {resized_w}x{resized_h}"
            ) from error
        resized = cv2.resize(rgb, (resized_w, resized_h), interpolation=cv2.INTER_LINEAR)
    else:
        resized = rgb
    canvas = np.full((size, size, 3), PAD_VALUE, dtype=np.uint8)
    canvas[pad_top : pad_top + resized_h, pad_left : pad_left + resized_w] = resized
    return canvas, geometry


def to_input_tensor(boxed):
    """uint8 HxWx3 RGB -> contiguous float32 1x3xHxW in [0, 1]."""
    import numpy as np

    return np.ascontiguousarray(boxed.transpose(2, 0, 1)[None].astype(np.float32) / 255.0)


# ----------------------------------------------------------------------------------- decoding


def decode_output(raw):
    """Validate a raw YOLO-pose output and return a (N, 56) float32 array of finite candidates.

    Accepts ``(1, 56, N)``, ``(56, N)``, or the transposed ``(1, N, 56)`` / ``(N, 56)`` layouts.
    Candidates with a non-finite box or person confidence are dropped; non-finite joint values
    are kept here and neutralized in ``person_keypoints``.
    """
    import numpy as np

    array = np.asarray(raw)
    if not np.issubdtype(array.dtype, np.number):
        raise ValueError(f"Pose output must be numeric, got dtype {array.dtype}")
    if array.ndim == 3:
        if array.shape[0] != 1:
            raise ValueError(f"Expected batch size 1, got output shape {array.shape}")
        array = array[0]
    if array.ndim != 2:
        raise ValueError(f"Expected a (1, 56, N) pose output, got shape {array.shape}")
    if array.shape[0] == OUTPUT_ROWS and array.shape[1] != OUTPUT_ROWS:
        array = array.T
    elif array.shape[0] == OUTPUT_ROWS and array.shape[1] == OUTPUT_ROWS:
        array = array.T  # Ambiguous square output; the exported layout is rows-first.
    elif array.shape[1] != OUTPUT_ROWS:
        raise ValueError(
            f"Expected {OUTPUT_ROWS} output rows (4 box + 1 confidence + 17 x 3 joints), got "
            f"shape {array.shape}"
        )
    candidates = np.asarray(array, dtype=np.float32)
    finite_head = np.isfinite(candidates[:, :5]).all(axis=1)
    return candidates[finite_head]


def boxes_xyxy(candidates):
    """Centre-size boxes (columns 0-3) -> corner boxes."""
    import numpy as np

    cx, cy, w, h = (candidates[:, i] for i in range(4))
    return np.stack([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], axis=1)


def box_area(boxes):
    import numpy as np

    return np.clip(boxes[..., 2] - boxes[..., 0], 0, None) * np.clip(
        boxes[..., 3] - boxes[..., 1], 0, None
    )


def nms(boxes, scores, iou_threshold):
    """Greedy non-maximum suppression; returns kept indices in descending score order."""
    import numpy as np

    order = np.argsort(-scores, kind="stable")
    keep = []
    while order.size:
        best = order[0]
        keep.append(int(best))
        rest = order[1:]
        if not rest.size:
            break
        x1 = np.maximum(boxes[best, 0], boxes[rest, 0])
        y1 = np.maximum(boxes[best, 1], boxes[rest, 1])
        x2 = np.minimum(boxes[best, 2], boxes[rest, 2])
        y2 = np.minimum(boxes[best, 3], boxes[rest, 3])
        inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
        union = box_area(boxes[best]) + box_area(boxes[rest]) - inter
        iou = np.where(union > 0, inter / np.where(union > 0, union, 1), 0.0)
        order = rest[iou <= iou_threshold]
    return keep


def detect_people(raw, *, min_confidence=0.5, iou_threshold=0.7):
    """Return candidates (rows of 56) that pass the confidence filter and NMS, best first."""
    candidates = decode_output(raw)
    if not candidates.size:
        return candidates
    scores = candidates[:, 4]
    positive_box = (candidates[:, 2] > 0) & (candidates[:, 3] > 0)
    passing = candidates[(scores >= min_confidence) & positive_box]
    if not passing.size:
        return passing
    keep = nms(boxes_xyxy(passing), passing[:, 4], iou_threshold)
    return passing[keep]


def person_keypoints(candidate, geometry, image_size):
    """Map one candidate's 17 joints from letterboxed input pixels to normalized original coords.

    Confidence is clamped to [0, 1]; a joint with a non-finite coordinate or confidence becomes
    ``[0.0, 0.0, 0.0]``. Joints outside the original image keep their coordinates with confidence 0.
    """
    from math import isfinite

    scale, pad_left, pad_top, _, _ = geometry
    width, height = image_size
    joints = []
    for index in range(len(COCO_JOINTS)):
        x_in, y_in, score = (float(v) for v in candidate[5 + 3 * index : 8 + 3 * index])
        if not (isfinite(x_in) and isfinite(y_in) and isfinite(score)):
            joints.append([0.0, 0.0, 0.0])
            continue
        x = (x_in - pad_left) / scale / width
        y = (y_in - pad_top) / scale / height
        confidence = min(1.0, max(0.0, score))
        if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
            confidence = 0.0
        joints.append([x, y, confidence])
    return joints


def select_person(
    raw, geometry, image_size, *, min_confidence=0.5, iou_threshold=0.7, on_multiple="abstain"
):
    """Return (keypoints or None, diagnostics) for a raw output and the letterbox geometry."""
    people = detect_people(raw, min_confidence=min_confidence, iou_threshold=iou_threshold)
    count = int(len(people))
    if count == 0:
        return None, {"people": 0, "reason": "no person above confidence threshold"}
    if count > 1 and on_multiple == "abstain":
        return None, {
            "people": count,
            "reason": f"{count} people detected; abstaining rather than choosing one",
            "confidences": [float(p[4]) for p in people],
        }
    best = people[0]
    return person_keypoints(best, geometry, image_size), {
        "people": count,
        "reason": "single person" if count == 1 else "most confident of several people",
        "person_confidence": float(best[4]),
    }
