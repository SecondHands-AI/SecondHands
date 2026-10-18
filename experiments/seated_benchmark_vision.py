"""Offline image adapters for the seated-person model comparison.

The caller owns wall-clock timing and error handling. Coordinates use original
image pixels. Confidence measures detection strength, not localization accuracy.
Model loading never downloads or replaces checkpoints.
"""

from __future__ import annotations

import ast
import hashlib
import importlib.util
from pathlib import Path
from typing import Any

PARTS = ("face", "hands", "knees", "legs")
HAND_CONNECTIONS = (
    (0, 1),
    (1, 2),
    (2, 3),
    (3, 4),
    (0, 5),
    (5, 6),
    (6, 7),
    (7, 8),
    (5, 9),
    (9, 10),
    (10, 11),
    (11, 12),
    (9, 13),
    (13, 14),
    (14, 15),
    (15, 16),
    (13, 17),
    (0, 17),
    (17, 18),
    (18, 19),
    (19, 20),
)


def _empty(capabilities: dict[str, str], output_kind: str = "spatial") -> dict[str, Any]:
    return {
        "status": "ok",
        "output_kind": output_kind,
        "capabilities": capabilities,
        "features": {
            part: {
                "status": "unsupported" if capabilities[part] == "unsupported" else "not_detected",
                "count": None if capabilities[part] == "unsupported" else 0,
            }
            for part in PARTS
        },
        "overlay": {"points": [], "lines": [], "boxes": []},
        "raw_output": {},
        "notes": [],
    }


def _set_feature(result: dict[str, Any], part: str, count: int, score=None, notes=None):
    feature = {"status": "detected" if count else "not_detected", "count": count}
    if score is not None:
        feature["confidence"] = float(score)
    if notes:
        feature["notes"] = notes
    result["features"][part] = feature


def _checkpoint(spec: dict[str, Any], root: Path, filename: str, directory: str) -> Path:
    for item in spec.get("checkpointfiles", spec.get("files", [])):
        value = item.get("path", "") if isinstance(item, dict) else str(item)
        if Path(value).name == filename:
            candidate = Path(value)
            path = candidate if candidate.is_absolute() else root / candidate
            if not path.is_file():
                raise FileNotFoundError(f"Missing checkpoint: {filename}")
            return path
    path = root / directory / filename
    if not path.is_file():
        raise FileNotFoundError(f"Missing checkpoint: {filename}")
    return path


def _point(x, y, label, part, score=None):
    point = {"x": float(x), "y": float(y), "label": label, "part": part}
    if score is not None:
        point["score"] = float(score)
    return point


def _line(a, b, part):
    return {"x1": a[0], "y1": a[1], "x2": b[0], "y2": b[1], "part": part}


def _landmarks(landmarks, width, height):
    return [
        {
            "x": float(p.x * width),
            "y": float(p.y * height),
            "z_normalized": float(p.z),
            "visibility": getattr(p, "visibility", None),
            "presence": getattr(p, "presence", None),
        }
        for p in landmarks
    ]


def _visible(point, width, height, threshold):
    return (
        0 <= point["x"] < width
        and 0 <= point["y"] < height
        and (point.get("visibility") is None or point["visibility"] >= threshold)
        and (point.get("presence") is None or point["presence"] >= threshold)
    )


class MediaPipeAdapter:
    """Each task is independent; no face or hand detector is borrowed from another row."""

    def __init__(self, spec, root, kind):
        import mediapipe as mp

        self.mp = mp
        self.kind = kind
        self.threshold = float(spec.get("confidence_threshold", 0.5))
        names = {
            "face-landmarker": "face_landmarker.task",
            "gesture-recognizer": "gesture_recognizer.task",
            "pose-landmarker": "pose_landmarker_full.task",
            "face-detector": "blaze_face_short_range.tflite",
        }
        path = _checkpoint(spec, root, names[kind], "artifacts/mediapipe")
        self.metadata = {
            "implementation": "MediaPipe Tasks",
            "checkpoint": path.name,
            "running_mode": "IMAGE",
            "confidence_threshold": self.threshold,
            "device": "CPU",
            "independent_images": True,
            "cpu_threads": "runtime-managed; not controlled by the benchmark",
        }
        base = mp.tasks.BaseOptions(model_asset_path=str(path))
        vision = mp.tasks.vision
        common = {"base_options": base, "running_mode": vision.RunningMode.IMAGE}
        if kind == "face-landmarker":
            options = vision.FaceLandmarkerOptions(
                **common,
                num_faces=5,
                min_face_detection_confidence=self.threshold,
                min_face_presence_confidence=self.threshold,
                output_face_blendshapes=False,
                output_facial_transformation_matrixes=False,
            )
            self.model = vision.FaceLandmarker.create_from_options(options)
            self.capabilities = dict(
                face="direct", hands="unsupported", knees="unsupported", legs="unsupported"
            )
        elif kind == "gesture-recognizer":
            options = vision.GestureRecognizerOptions(
                **common,
                num_hands=4,
                min_hand_detection_confidence=self.threshold,
                min_hand_presence_confidence=self.threshold,
            )
            self.model = vision.GestureRecognizer.create_from_options(options)
            self.capabilities = dict(
                face="unsupported", hands="direct", knees="unsupported", legs="unsupported"
            )
        elif kind == "pose-landmarker":
            options = vision.PoseLandmarkerOptions(
                **common,
                num_poses=5,
                min_pose_detection_confidence=self.threshold,
                min_pose_presence_confidence=self.threshold,
                output_segmentation_masks=False,
            )
            self.model = vision.PoseLandmarker.create_from_options(options)
            self.capabilities = dict(face="proxy", hands="proxy", knees="direct", legs="direct")
        else:
            options = vision.FaceDetectorOptions(**common, min_detection_confidence=self.threshold)
            self.model = vision.FaceDetector.create_from_options(options)
            self.capabilities = dict(
                face="direct", hands="unsupported", knees="unsupported", legs="unsupported"
            )

    def close(self):
        self.model.close()

    def infer(self, image_path):
        import numpy as np
        from PIL import Image

        with Image.open(image_path) as image:
            pixels = np.asarray(image.convert("RGB"))
        height, width = pixels.shape[:2]
        image = self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=pixels)
        result = _empty(self.capabilities)
        result["raw_output"]["threshold"] = self.threshold
        if self.kind == "gesture-recognizer":
            output = self.model.recognize(image)
            groups = [_landmarks(group, width, height) for group in output.hand_landmarks]
            result["raw_output"]["hand_landmarks"] = groups
            result["raw_output"]["gesture_categories"] = [
                [{"label": c.category_name, "score": float(c.score)} for c in group]
                for group in output.gestures
            ]
            result["raw_output"]["handedness"] = [
                [{"label": c.category_name, "score": float(c.score)} for c in group]
                for group in output.handedness
            ]
            valid = [g for g in groups if all(_visible(p, width, height, 0) for p in g)]
            for hand_index, group in enumerate(valid):
                for index, point in enumerate(group):
                    result["overlay"]["points"].append(
                        _point(point["x"], point["y"], f"hand_{hand_index}_{index}", "hands")
                    )
                for a, b in HAND_CONNECTIONS:
                    result["overlay"]["lines"].append(
                        _line(
                            (group[a]["x"], group[a]["y"]), (group[b]["x"], group[b]["y"]), "hands"
                        )
                    )
            _set_feature(
                result,
                "hands",
                len(valid),
                notes="Counts complete 21-point hand predictions inside the image. "
                "Gesture and handedness scores are not hand-detection confidence.",
            )
        elif self.kind == "face-landmarker":
            output = self.model.detect(image)
            groups = [_landmarks(group, width, height) for group in output.face_landmarks]
            result["raw_output"]["face_landmarks"] = groups
            for group in groups:
                xs, ys = [p["x"] for p in group], [p["y"] for p in group]
                result["overlay"]["boxes"].append(
                    {
                        "x": min(xs),
                        "y": min(ys),
                        "width": max(xs) - min(xs),
                        "height": max(ys) - min(ys),
                        "part": "face",
                        "label": "face landmark bounds",
                    }
                )
                result["overlay"]["points"].extend(
                    _point(p["x"], p["y"], f"face_{i}", "face") for i, p in enumerate(group)
                )
            _set_feature(
                result,
                "face",
                len(groups),
                notes="Face landmark bounds; this API does not expose a per-face detection score.",
            )
        elif self.kind == "face-detector":
            output = self.model.detect(image)
            detections = []
            for detection in output.detections:
                box = detection.bounding_box
                score = max((c.score for c in detection.categories), default=0.0)
                item = {
                    "x": box.origin_x,
                    "y": box.origin_y,
                    "width": box.width,
                    "height": box.height,
                    "part": "face",
                    "label": "face",
                    "score": score,
                }
                result["overlay"]["boxes"].append(item)
                detections.append(dict(item))
            result["raw_output"]["detections"] = detections
            _set_feature(
                result, "face", len(detections), max((d["score"] for d in detections), default=None)
            )
        else:
            output = self.model.detect(image)
            groups = [_landmarks(group, width, height) for group in output.pose_landmarks]
            result["raw_output"]["pose_landmarks"] = groups
            counts = dict.fromkeys(PARTS, 0)
            scores = {part: [] for part in PARTS}
            for group in groups:
                good = [_visible(p, width, height, self.threshold) for p in group]
                for part, indices in (("hands", (15, 16)), ("knees", (25, 26))):
                    for index in indices:
                        if good[index]:
                            counts[part] += 1
                            scores[part].append(
                                min(group[index]["visibility"], group[index]["presence"])
                            )
                if all(good[i] for i in (0, 2, 5)):
                    counts["face"] += 1
                    scores["face"].append(
                        min(min(group[i]["visibility"], group[i]["presence"]) for i in (0, 2, 5))
                    )
                for chain in ((23, 25, 27), (24, 26, 28)):
                    if all(good[i] for i in chain):
                        counts["legs"] += 1
                        scores["legs"].append(
                            min(min(group[i]["visibility"], group[i]["presence"]) for i in chain)
                        )
                        for a, b in zip(chain, chain[1:], strict=False):
                            result["overlay"]["lines"].append(
                                _line(
                                    (group[a]["x"], group[a]["y"]),
                                    (group[b]["x"], group[b]["y"]),
                                    "legs",
                                )
                            )
                labels = {
                    0: ("nose", "face"),
                    2: ("left_eye", "face"),
                    5: ("right_eye", "face"),
                    15: ("left_wrist", "hands"),
                    16: ("right_wrist", "hands"),
                    23: ("left_hip", "legs"),
                    24: ("right_hip", "legs"),
                    25: ("left_knee", "knees"),
                    26: ("right_knee", "knees"),
                    27: ("left_ankle", "legs"),
                    28: ("right_ankle", "legs"),
                }
                for index, (label, part) in labels.items():
                    if good[index]:
                        p = group[index]
                        result["overlay"]["points"].append(
                            _point(p["x"], p["y"], label, part, min(p["visibility"], p["presence"]))
                        )
            for part in PARTS:
                _set_feature(result, part, counts[part], max(scores[part], default=None))
            result["notes"].extend(
                [
                    "Face is a nose-plus-two-eyes proxy; hands are wrist proxies, "
                    "not detailed hands.",
                    "A leg requires an in-frame hip, knee and ankle, each meeting both visibility "
                    "and presence thresholds. A knee requires its own qualifying landmark.",
                ]
            )
        return result


def _source_path(spec, root, name):
    directory = Path(spec.get("source_dir", root / "artifacts/seated-benchmark/sources"))
    if not directory.is_absolute():
        directory = root / directory
    path = directory / name
    if not path.is_file():
        raise FileNotFoundError(f"Missing reviewed architecture source: {name}")
    return path


def _source_module(path):
    spec = importlib.util.spec_from_file_location(f"benchmark_{path.stem}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_state(torch, path):
    state = torch.load(path, map_location="cpu", weights_only=True)
    if isinstance(state, dict) and "state_dict" in state:
        state = state["state_dict"]
    return state


def _summary(tensor):
    import torch

    tensor = tensor.detach().float().cpu()
    return {
        "shape": list(tensor.shape),
        "finite": bool(torch.isfinite(tensor).all()),
        "minimum": float(tensor.min()),
        "maximum": float(tensor.max()),
        "mean": float(tensor.mean()),
        "l2_norm": float(torch.linalg.vector_norm(tensor)),
    }


class PoseNetAdapter:
    """Pinned upstream architecture and multiperson decoder, using downloaded weights."""

    def __init__(self, spec, root):
        import numpy as np
        import torch

        self.torch = torch
        torch.set_num_threads(int(spec.get("cpu_threads", 4)))
        self.threshold = float(spec.get("confidence_threshold", 0.5))
        self.pose_threshold = float(spec.get("pose_threshold", 0.25))
        architecture = _source_path(spec, root, "posenet_mobilenet_v1.py")
        model = _source_module(architecture).MobileNetV1(101, output_stride=16)
        path = _checkpoint(spec, root, "mobilenet_v1_101.pth", "artifacts/models/posenet-mobilenet")
        model.load_state_dict(_load_state(torch, path), strict=True)
        self.model = model.eval()
        namespace = {"np": np, "torch": torch, "nn": torch.nn, "F": torch.nn.functional}
        self.source_hashes = {
            architecture.name: hashlib.sha256(architecture.read_bytes()).hexdigest()
        }
        for name in ("posenet_constants.py", "posenet_decode.py", "posenet_decode_multi.py"):
            source = _source_path(spec, root, name)
            self.source_hashes[name] = hashlib.sha256(source.read_bytes()).hexdigest()
            tree = ast.parse(source.read_text(encoding="utf-8"), filename=name)
            # The three source files import each other through the posenet package.
            # Loading their definitions into one namespace avoids installing that
            # package and its downloader; numerical code is unchanged.
            tree.body = [
                node
                for node in tree.body
                if not (
                    isinstance(node, ast.ImportFrom) and (node.module or "").startswith("posenet")
                )
            ]
            exec(compile(tree, name, "exec"), namespace)
        self.decode = namespace["decode_multiple_poses"]
        self.names = namespace["PART_NAMES"]
        self.capabilities = dict(face="proxy", hands="proxy", knees="direct", legs="direct")
        self.metadata = {
            "implementation": "Pinned rwightman/posenet-pytorch architecture and decoder",
            "architecture_revision": "6f7376d47683553b99d6b67734bc8b368dbcda73",
            "device": "CPU",
            "input_size": [513, 257],
            "keypoint_threshold": self.threshold,
            "pose_threshold": self.pose_threshold,
            "source_sha256": self.source_hashes,
            "cpu_threads": torch.get_num_threads(),
        }

    def infer(self, image_path):
        import numpy as np
        from PIL import Image

        with Image.open(image_path) as image:
            image = image.convert("RGB")
        width, height = image.size
        # The Qualcomm app uses a 513x257 aspect-preserving padded RGB input.
        target_width, target_height = 257, 513
        scale = min(target_width / width, target_height / height)
        new_width, new_height = round(width * scale), round(height * scale)
        left, top = (target_width - new_width) // 2, (target_height - new_height) // 2
        canvas = Image.new("RGB", (target_width, target_height))
        canvas.paste(image.resize((new_width, new_height), Image.Resampling.BILINEAR), (left, top))
        pixels = np.asarray(canvas, dtype=np.float32).copy() / 127.5 - 1.0
        tensor = self.torch.from_numpy(pixels).permute(2, 0, 1).unsqueeze(0)
        with self.torch.inference_mode():
            outputs = self.model(tensor)
            pose_scores, joint_scores, coordinates = self.decode(
                *(output[0] for output in outputs),
                output_stride=16,
                max_pose_detections=5,
                score_threshold=0.25,
                min_pose_score=self.pose_threshold,
            )
        # Decoder coordinates are y,x in the padded model input.
        coordinates[:, :, 0] = (coordinates[:, :, 0] - top) * height / new_height
        coordinates[:, :, 1] = (coordinates[:, :, 1] - left) * width / new_width
        result = _empty(self.capabilities)
        result["raw_output"] = {
            "pose_scores": pose_scores.tolist(),
            "joint_scores": joint_scores.tolist(),
            "coordinates_yx": coordinates.tolist(),
            "joint_names": self.names,
            "keypoint_threshold": self.threshold,
            "pose_threshold": self.pose_threshold,
            "root_threshold": 0.25,
            "input_size": [513, 257],
            "source_sha256": self.source_hashes,
            "network_output_shapes": [list(value.shape) for value in outputs],
        }
        counts = dict.fromkeys(PARTS, 0)
        scores = {part: [] for part in PARTS}
        for pose_score, confidence, points in zip(
            pose_scores, joint_scores, coordinates, strict=True
        ):
            if pose_score < self.pose_threshold:
                continue
            good = [
                score >= self.threshold and 0 <= y < height and 0 <= x < width
                for score, (y, x) in zip(confidence, points, strict=True)
            ]
            if all(good[i] for i in (0, 1, 2)):
                counts["face"] += 1
                scores["face"].append(min(confidence[i] for i in (0, 1, 2)))
            for part, indices in (("hands", (9, 10)), ("knees", (13, 14))):
                for index in indices:
                    if good[index]:
                        counts[part] += 1
                        scores[part].append(confidence[index])
            for chain in ((11, 13, 15), (12, 14, 16)):
                if all(good[i] for i in chain):
                    counts["legs"] += 1
                    scores["legs"].append(min(confidence[i] for i in chain))
                    for a, b in zip(chain, chain[1:], strict=False):
                        result["overlay"]["lines"].append(
                            _line(
                                (float(points[a, 1]), float(points[a, 0])),
                                (float(points[b, 1]), float(points[b, 0])),
                                "legs",
                            )
                        )
            for i, (y, x) in enumerate(points):
                if good[i]:
                    part = (
                        "face"
                        if i <= 4
                        else "hands"
                        if i in (9, 10)
                        else "knees"
                        if i in (13, 14)
                        else "legs"
                        if i >= 11
                        else "body"
                    )
                    result["overlay"]["points"].append(
                        _point(x, y, self.names[i], part, confidence[i])
                    )
        for part in PARTS:
            _set_feature(result, part, counts[part], max(scores[part], default=None))
        result["notes"] = [
            "Face is a nose-plus-two-eyes proxy; hands are wrist proxies, not detailed hands.",
            "Each leg requires an in-frame hip, knee and ankle above the keypoint threshold.",
            "Uses pinned upstream multiperson decoding; all decoded coordinates are retained.",
        ]
        return result


class NonlocalizingAdapter:
    """Run relevant visual features without pretending classification locates body parts."""

    def __init__(self, spec, root, kind):
        import torch
        import torchvision

        self.torch = torch
        torch.set_num_threads(int(spec.get("cpu_threads", 4)))
        self.kind = kind
        self.metadata = {"device": "CPU", "cpu_threads": torch.get_num_threads()}
        if kind == "mobilenet-v2":
            source = _source_path(spec, root, "tonylins_mobilenet_v2.py")
            model = _source_module(source).MobileNetV2(n_class=1000, input_size=224, width_mult=1)
            path = _checkpoint(spec, root, "mobilenet_v2.pth.tar", "artifacts/models/mobilenet-v2")
            state = _load_state(torch, path)
            model.load_state_dict(
                {k.replace("classifier.1", "classifier"): v for k, v in state.items()}, strict=True
            )
            self.metadata["architecture_source_sha256"] = hashlib.sha256(
                source.read_bytes()
            ).hexdigest()
            self.transform = torchvision.transforms.Compose(
                [
                    torchvision.transforms.Resize(256),
                    torchvision.transforms.CenterCrop(224),
                    torchvision.transforms.ToTensor(),
                    torchvision.transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
                ]
            )
        elif kind == "mobilenet-v3-small":
            model = torchvision.models.mobilenet_v3_small(weights=None)
            path = _checkpoint(
                spec, root, "mobilenet_v3_small-047dcff4.pth", "artifacts/models/mobilenet-v3-small"
            )
            model.load_state_dict(_load_state(torch, path), strict=True)
            self.transform = (
                torchvision.models.MobileNet_V3_Small_Weights.IMAGENET1K_V1.transforms()
            )
        elif kind == "deeplabv3":
            model = torchvision.models.segmentation.deeplabv3_resnet50(
                weights=None,
                weights_backbone=None,
                num_classes=21,
                aux_loss=True,
            )
            path = _checkpoint(
                spec, root, "deeplabv3_resnet50_coco-cd0a2569.pth", "artifacts/models/deeplabv3"
            )
            model.load_state_dict(_load_state(torch, path), strict=True)
            weights = torchvision.models.segmentation.DeepLabV3_ResNet50_Weights
            self.transform = weights.COCO_WITH_VOC_LABELS_V1.transforms()
        else:
            raise ValueError(f"Unknown nonlocalizing model: {kind}")
        self.model = model.eval()

    def infer(self, image_path):
        from PIL import Image

        with Image.open(image_path) as image:
            image = image.convert("RGB")
        tensor = self.transform(image).unsqueeze(0)
        with self.torch.inference_mode():
            output = self.model(tensor)
        output_kind = "segmentation" if self.kind == "deeplabv3" else "classification"
        result = _empty(dict.fromkeys(PARTS, "unsupported"), output_kind)
        result["raw_output"] = {"input_shape": list(tensor.shape), **self.metadata}
        if isinstance(output, dict):
            result["raw_output"]["outputs"] = {
                key: _summary(value) for key, value in output.items()
            }
            labels, counts = output["out"].argmax(dim=1).unique(return_counts=True)
            result["raw_output"]["segmentation_pixel_counts"] = {
                str(int(label)): int(count) for label, count in zip(labels, counts, strict=True)
            }
            result["notes"] = [
                "Semantic person segmentation has no separate face, hand, knee or leg classes; "
                "person pixels are not counted as localized body parts.",
            ]
        else:
            result["raw_output"]["output"] = _summary(output)
            probabilities = self.torch.softmax(output.float(), dim=-1)
            scores, indices = probabilities.topk(5, dim=-1)
            result["raw_output"]["top5_class_indices"] = indices[0].tolist()
            result["raw_output"]["top5_scores"] = scores[0].tolist()
            result["notes"] = [
                "Whole-image ImageNet classification does not localize the requested body parts."
            ]
        return result


class UnsupportedEmotionAdapter:
    """Inventory an incompatible task without inferring emotions from photographs."""

    metadata = {
        "implementation": "Compatibility assessment only",
        "inference_performed": False,
        "reason": "Requires an existing face crop; predicts emotion rather than "
        "body-part locations.",
    }

    def infer(self, image_path):
        result = _empty(dict.fromkeys(PARTS, "unsupported"), "unsupported")
        result["status"] = "unsupported"
        result["raw_output"] = {"inference_performed": False}
        result["notes"] = [
            self.metadata["reason"],
            "No emotion inference or model timing was performed.",
        ]
        return result


def load(model_spec: dict[str, Any], repo_root):
    """Return an adapter with infer(image_path), and close() where resources need release."""
    root = Path(repo_root)
    key = str(model_spec.get("id", model_spec.get("family", ""))).lower().replace("_", "-")
    aliases = {
        "mediapipe-face-landmarker": "face-landmarker",
        "face-landmarker": "face-landmarker",
        "mediapipe-gesture-recognizer": "gesture-recognizer",
        "gesture-recognizer": "gesture-recognizer",
        "mediapipe-pose-estimation": "pose-landmarker",
        "mediapipe-pose": "pose-landmarker",
        "mediapipe-pose-landmarker": "pose-landmarker",
        "pose-landmarker": "pose-landmarker",
        "mediapipe-face-detection": "face-detector",
        "mediapipe-face-detector": "face-detector",
        "face-detector": "face-detector",
    }
    if key in aliases:
        return MediaPipeAdapter(model_spec, root, aliases[key])
    if key in ("posenet-mobilenet", "posenet-mobilenet-v1", "posenet"):
        return PoseNetAdapter(model_spec, root)
    if key == "hsemotion-efficientnet-b0":
        return UnsupportedEmotionAdapter()
    if key in ("mobilenet-v2", "mobilenet-v3-small", "deeplabv3"):
        return NonlocalizingAdapter(model_spec, root, key)
    raise ValueError(f"Unknown vision benchmark model: {key}")
