"""RTMPose-s on the Snapdragon NPU through the native ExecuTorch QNN stream process.

The Python runtime cannot load the Qualcomm delegate on Windows ARM64, so inference runs
in `secondhands_qnn_stream.exe` (source: `experiments/qnn/qnn_stream.cpp` on the laptop
branch), a child process that loads the `.pte` once and exchanges raw float32 tensors over
its standard input and output. `StreamRunner` owns that process and the wire protocol:

- On start the process writes `uint32 0x5348514e` and `uint32 total_input_floats`.
- Per frame the host writes `uint32 total_input_floats` and the float32 inputs in order.
- The process replies `uint32 n_outputs`, then per output `uint32 count` and `count`
  float32 values, then one `float64` with the forward time in milliseconds.
- Closing standard input ends the process; a nonzero exit code is a protocol error.

RTMPose is top-down (one person crop in, 17 joints out) and there is no detector on the
NPU, so `QnnRtmposeBackend` tracks the crop itself: the region of interest when one is
given, else the previous joints' extent padded like mmpose, else a default box over the
middle 60 % of the frame. The crop recentres on the joints every frame and falls back
to the default (or the ROI) after `lost_frames` consecutive frames with a mean joint
score below `min_score`.
"""

import os
import struct
import subprocess
from collections.abc import Sequence
from pathlib import Path
from time import perf_counter
from typing import Protocol, runtime_checkable

import numpy as np

from .base import COCO_JOINTS, Keypoints, validate_rgb
from .rtmpose_decode import (
    INPUT_H,
    INPUT_W,
    SIMCC_X_BINS,
    SIMCC_Y_BINS,
    crop_box,
    decode_simcc,
    preprocess,
)

RUNTIME = "executorch-qnn-htp"
MAGIC = 0x5348514E
INPUT_ELEMENTS = 3 * INPUT_H * INPUT_W

SDK_ENV = "SECONDHANDS_QNN_SDK"
STREAM_EXE_ENV = "SECONDHANDS_QNN_STREAM_EXE"
PTE_ENV = "SECONDHANDS_RTMPOSE_PTE"
DEFAULT_SDK_ROOT = Path("artifacts/qnn/qairt/2.37.0.250724")
DEFAULT_STREAM_EXE = Path("artifacts/qnn/build-stream/secondhands_qnn_stream.exe")
DEFAULT_PTE_PATH = Path("artifacts/qnn/rtmpose/rtmpose_qnn.pte")
DEFAULT_LOG_PATH = Path("data/qnn_stream.log")
DEFAULT_BOX = (0.2, 0.2, 0.8, 0.8)

Box = tuple[float, float, float, float]


@runtime_checkable
class Runner(Protocol):
    """What the backend needs from the transport; tests inject a fake."""

    def run(self, inputs: np.ndarray) -> tuple[list[np.ndarray], float]:
        """Send one float32 input tensor; return the flat float32 outputs and native ms."""
        ...

    def close(self) -> None: ...


def stream_environment(sdk_root: Path, exe_dir: Path) -> dict[str, str]:
    """Environment for the stream process: QNN libraries on PATH and the DSP skeleton path."""
    env = dict(os.environ)
    qnn_lib = sdk_root / "lib" / "aarch64-windows-msvc"
    env["PATH"] = os.pathsep.join([str(qnn_lib), str(exe_dir), env.get("PATH", "")])
    env["ADSP_LIBRARY_PATH"] = str(sdk_root / "lib" / "hexagon-v73" / "unsigned")
    env["QNN_SDK_ROOT"] = str(sdk_root)
    return env


class StreamRunner:
    """One native stream process over binary pipes.

    `command` is the full argument list (the executable followed by the `.pte` path).
    `cwd` is the model's folder by default, because the runner resolves files relative
    to its working directory. Standard error goes to `log_path`.
    """

    def __init__(
        self,
        command: Sequence[str | Path],
        *,
        env: dict[str, str] | None = None,
        cwd: str | Path | None = None,
        log_path: str | Path = DEFAULT_LOG_PATH,
    ):
        self.command = [str(part) for part in command]
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._log = open(self.log_path, "ab")
        try:
            self._process = subprocess.Popen(
                self.command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=self._log,
                env=env,
                cwd=str(cwd) if cwd is not None else None,
            )
        except OSError:
            self._log.close()
            raise
        header = self._read(8, "header")
        magic, self.input_elements = struct.unpack("<II", header)
        if magic != MAGIC:
            self.close()
            raise RuntimeError(f"Unexpected stream header {magic:#x} from {self.command[0]}")

    def _read(self, count: int, what: str) -> bytes:
        data = bytearray()
        while len(data) < count:
            chunk = self._process.stdout.read(count - len(data))
            if not chunk:
                code = self._process.poll()
                self.close()
                raise RuntimeError(
                    f"Stream process ended while reading the {what} (exit code {code}); "
                    f"see {self.log_path}"
                )
            data.extend(chunk)
        return bytes(data)

    def run(self, inputs: np.ndarray) -> tuple[list[np.ndarray], float]:
        flat = np.ascontiguousarray(inputs, dtype="<f4").reshape(-1)
        if flat.size != self.input_elements:
            raise ValueError(f"Model expects {self.input_elements} floats, got {flat.size}")
        stdin = self._process.stdin
        stdin.write(struct.pack("<I", flat.size))
        stdin.write(flat.tobytes())
        stdin.flush()
        (count_outputs,) = struct.unpack("<I", self._read(4, "output count"))
        outputs = []
        for _ in range(count_outputs):
            (count,) = struct.unpack("<I", self._read(4, "output size"))
            outputs.append(np.frombuffer(self._read(4 * count, "output"), dtype="<f4").copy())
        (milliseconds,) = struct.unpack("<d", self._read(8, "timing"))
        return outputs, milliseconds

    def close(self) -> None:
        process = getattr(self, "_process", None)
        if process is None:
            return
        self._process = None
        for pipe in (process.stdin, process.stdout):
            if pipe is not None:
                try:
                    pipe.close()
                except OSError:
                    pass
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        self.exit_code = process.returncode
        self._log.close()

    @classmethod
    def launch(
        cls,
        stream_exe: str | Path,
        pte_path: str | Path,
        sdk_root: str | Path,
        log_path: str | Path = DEFAULT_LOG_PATH,
    ) -> "StreamRunner":
        """Start the native process with the QNN SDK on its path and the model folder as cwd."""
        exe, pte, sdk = Path(stream_exe).resolve(), Path(pte_path).resolve(), Path(sdk_root)
        return cls(
            [exe, pte.name],
            env=stream_environment(sdk.resolve(), exe.parent),
            cwd=pte.parent,
            log_path=log_path,
        )


def _env_path(name: str, default: Path) -> Path:
    return Path(os.environ.get(name) or default)


def _validate_box(box: Box, name: str) -> Box:
    if len(box) != 4 or not (0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1):
        raise ValueError(f"{name} must be (x0, y0, x1, y1) in [0, 1] with x0 < x1, y0 < y1")
    return tuple(float(v) for v in box)


def split_outputs(outputs: Sequence[np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """Identify the SimCC x and y tensors by size and reshape them to `(1, 17, bins)`."""
    by_size = {int(output.size): output for output in outputs}
    joints = len(COCO_JOINTS)
    try:
        simcc_x = by_size[joints * SIMCC_X_BINS].reshape(1, joints, SIMCC_X_BINS)
        simcc_y = by_size[joints * SIMCC_Y_BINS].reshape(1, joints, SIMCC_Y_BINS)
    except KeyError as error:
        sizes = [int(output.size) for output in outputs]
        raise ValueError(f"Expected SimCC outputs of 6528 and 8704 floats, got {sizes}") from error
    return simcc_x, simcc_y


class QnnRtmposeBackend:
    """Pose backend over the RTMPose-s QNN `.pte` behind the native stream process."""

    runtime = RUNTIME

    def __init__(
        self,
        pte_path: str | Path | None = None,
        stream_exe: str | Path | None = None,
        sdk_root: str | Path | None = None,
        *,
        roi: Box | None = None,
        lock_iou: float = 0.3,
        lost_frames: int = 10,
        min_score: float = 0.3,
        model: str = "rtmpose-s",
        log_path: str | Path = DEFAULT_LOG_PATH,
        runner: Runner | None = None,
    ):
        del lock_iou  # Accepted for parity with the other backends; there is no detector.
        if lost_frames < 0 or not 0 <= min_score <= 1:
            raise ValueError("lost_frames must be nonnegative and min_score lie in [0, 1]")
        self.model = model
        self.min_score = min_score
        self.lost_frames = lost_frames
        self.roi = _validate_box(roi, "roi") if roi is not None else None
        self.default_box: Box = self.roi or DEFAULT_BOX
        self.box: Box | None = None  # The tracked crop from the previous joints.
        self.missed = 0
        self._lost = False  # True once the crop fell back after `lost_frames` misses.
        self.last_native_ms = 0.0
        if runner is None:
            pte = _env_path(PTE_ENV, DEFAULT_PTE_PATH) if pte_path is None else Path(pte_path)
            exe = (
                _env_path(STREAM_EXE_ENV, DEFAULT_STREAM_EXE)
                if stream_exe is None
                else Path(stream_exe)
            )
            sdk = _env_path(SDK_ENV, DEFAULT_SDK_ROOT) if sdk_root is None else Path(sdk_root)
            required = ((pte, "RTMPose .pte", PTE_ENV), (exe, "stream process", STREAM_EXE_ENV))
            for path, what, env_name in required:
                if not path.is_file():
                    raise FileNotFoundError(f"Missing {what} {path}; set {env_name}")
            if not sdk.is_dir():
                raise FileNotFoundError(f"Missing QNN SDK folder {sdk}; set {SDK_ENV}")
            runner = StreamRunner.launch(exe, pte, sdk, log_path)
            self.pte_path, self.stream_exe, self.sdk_root = pte, exe, sdk
        self._runner = runner

    def reset(self) -> None:
        self.box = None
        self.missed = 0
        self._lost = False

    def crop_for_frame(self) -> Box:
        return self.box if self.box is not None else self.default_box

    def infer(self, rgb: np.ndarray) -> Keypoints | None:
        validate_rgb(rgb)
        if self._runner is None:
            raise RuntimeError("Backend is closed")
        height, width = rgb.shape[:2]
        tracked = self.box is not None
        crop = self.crop_for_frame()
        pixels = (crop[0] * width, crop[1] * height, crop[2] * width, crop[3] * height)
        center, scale = crop_box(pixels)
        tensor = preprocess(rgb, center, scale)
        start = perf_counter()
        outputs, self.last_native_ms = self._runner.run(tensor)
        inference_ms = (perf_counter() - start) * 1000
        simcc_x, simcc_y = split_outputs(outputs)
        _, image_xy, scores = decode_simcc(simcc_x, simcc_y, center, scale)
        joints = np.empty((len(COCO_JOINTS), 3), dtype=np.float32)
        joints[:, 0] = image_xy[:, 0] / width
        joints[:, 1] = image_xy[:, 1] / height
        joints[:, 2] = scores
        np.clip(joints, 0.0, 1.0, out=joints)
        mean_score = float(np.clip(scores.mean(), 0.0, 1.0))
        used = self._normalized_crop(center, scale, width, height)
        if mean_score < self.min_score:
            self.missed += 1
            if self.missed > self.lost_frames and self.box is not None:
                self.box = None
                self._lost = True
            return None
        confident = joints[joints[:, 2] >= self.min_score]
        extent = confident if len(confident) >= 2 else joints
        self.box = (
            float(extent[:, 0].min()),
            float(extent[:, 1].min()),
            float(extent[:, 0].max()),
            float(extent[:, 1].max()),
        )
        if self.box[0] >= self.box[2] or self.box[1] >= self.box[3]:
            self.box = None  # Degenerate extent; try the default box next frame.
        lock = "held" if tracked else ("reacquired" if self._lost else "acquired")
        self.missed = 0
        self._lost = False
        return Keypoints(
            joints=tuple((float(x), float(y), float(c)) for x, y, c in joints),
            image_size=(width, height),
            inference_ms=inference_ms,
            runtime=self.runtime,
            model=self.model,
            person_confidence=mean_score,
            box=used,
            candidates=1,
            lock=lock,
        )

    @staticmethod
    def _normalized_crop(center, scale, width: int, height: int) -> Box:
        half = scale / 2
        return (
            min(max(float((center[0] - half[0]) / width), 0.0), 1.0),
            min(max(float((center[1] - half[1]) / height), 0.0), 1.0),
            min(max(float((center[0] + half[0]) / width), 0.0), 1.0),
            min(max(float((center[1] + half[1]) / height), 0.0), 1.0),
        )

    def close(self) -> None:
        """Stop the stream process and forget the tracked crop."""
        self.reset()
        if self._runner is not None:
            self._runner.close()
            self._runner = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
