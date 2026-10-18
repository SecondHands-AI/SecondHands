"""Explicit, checksum-verified download of the MediaPipe Pose Landmarker bundle."""

import hashlib
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlretrieve

POSE_MODELS = {
    "pose_landmarker_full": "5134a3aad27a58b93da0088d431f366da362b44e3ccfbe3462b3827a839011b1",
}
DEFAULT_MODEL_DIR = Path("artifacts/mediapipe")
DOWNLOAD_COMMAND = "python -m secondhands.perception download-pose-model"


def pose_model_path(model_dir=None):
    """Return the configured or default pose bundle path, or None when none exists."""
    configured = os.environ.get("SECONDHANDS_POSE_MODEL")
    if configured:
        path = Path(configured)
        return path if path.is_file() else None
    directory = Path(model_dir) if model_dir else DEFAULT_MODEL_DIR
    for name in ("pose_landmarker_full", "pose_landmarker_lite", "pose_landmarker_heavy"):
        path = directory / f"{name}.task"
        if path.is_file():
            return path
    return None


def download_pose_model(directory=DEFAULT_MODEL_DIR, name="pose_landmarker_full"):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    expected = POSE_MODELS[name]
    target = directory / f"{name}.task"
    if target.is_file() and hashlib.sha256(target.read_bytes()).hexdigest() == expected:
        return target
    url = f"https://storage.googleapis.com/mediapipe-models/pose_landmarker/{name}/float16/1/{name}.task"
    with NamedTemporaryFile(dir=directory, suffix=".part", delete=False) as handle:
        partial = Path(handle.name)
    try:
        urlretrieve(url, partial)
        if hashlib.sha256(partial.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Model checksum failed for {name}")
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)
    return target
