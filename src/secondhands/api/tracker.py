"""Tracker session: camera frames through a pose backend and the analysis engine.

The WebSocket at `/api/tracker` takes control messages from the UI and streams the
contract messages back (`pose`, `phase`, `stand`, `rep_event`, `shallow_attempt`,
`session_summary`). One process owns the camera: a second `start` while a session runs
is answered with `{"type": "error", "status": 409}`.

Control messages:

- `start {protocol, participant_label, camera_index, thresholds?, course?, preview?}`
  opens the camera and the pose backend and begins streaming. `thresholds` overrides
  fields of the protocol's counter thresholds (`SitToStandThresholds`,
  `SquatThresholds`, `GaitThresholds`, `TugThresholds`, `StepTestThresholds`, or
  `BalanceThresholds`); `course` overrides the marked course lines of the walking
  protocols (`gait-4m`, `tug`): `{axis: "x"|"y", start, finish, metres, band}`, see
  `analysis.gait.Course`.
- `set_thresholds {thresholds?, course?}` replaces the counter thresholds and the
  course and invalidates the running attempt: in-flight frames are discarded and
  counting restarts from zero.
- `start` also takes `hands_free: true`: the camera runs but analysis waits until the
  person holds a hand above their head (`analysis.start_gesture`); the service then sends
  `arming {state: "countdown", remaining_s}` once per second and `arming {state: "go"}`,
  and the attempt begins at that frame. Pose messages flow throughout. In a hands-free
  session, both hands held above the head for 1.5 s sends `gesture {action: "stop"}`;
  the UI then sends `stop`.
- `start` also takes `record_trace: true`: every frame's keypoints (joints only, never
  video) are written as JSONL to `traces/<session id>.jsonl` beside the database, in the
  format `KeypointFileSource` replays and the phase-classifier dataset builder reads.
  The summary and stored session carry `trace_file`.
- `cue` marks the operator's spoken "Go" for the timed up and go at the last frame
  time; the TUG clock starts there (without it, at the first movement, flagged).
- `stop` closes the camera, stores the session, and sends the `session_summary`.
- `mark_baseline` makes the last stored session the baseline for its participant and
  protocol; `note {text}` stores a clinician note on it.

Perception runs on one worker thread; analysis runs on the event loop. The pose
backend is selected by `SECONDHANDS_POSE_BACKEND` (default `executorch-xnnpack`) and
its model file by `SECONDHANDS_POSE_MODEL` (default
`artifacts/yolo-pose/yolo11n-pose_executorch_model/model.pte`). The NPU backend
`executorch-qnn-rtmpose` also reads `SECONDHANDS_RTMPOSE_PTE`, `SECONDHANDS_QNN_STREAM_EXE`,
and `SECONDHANDS_QNN_SDK` (see `perception/executorch_qnn_rtmpose.py`). When
`SECONDHANDS_VIDEO_SOURCE` names a video file, frames come from that file at its own
frame rate instead of the camera (a rehearsal without a camera); the last frame is held
once the file ends.

For the chair-stand protocols (`5xsts`, `cs-30`) the System 1 phase classifier runs
beside the rules when a model is configured; it never changes counts or times. On the
CPU, `SECONDHANDS_PHASE_CLASSIFIER` names the XNNPACK `.pte` (default
`artifacts/phase-classifier/phase_mlp_xnnpack.pte` when that file exists, else the
classifier is off; `off` turns it off). `SECONDHANDS_PHASE_CLASSIFIER_BACKEND=qnn` runs it
on the NPU instead, through a second native stream process over `SECONDHANDS_PHASE_PTE`
(see `analysis/phase_classifier.py`). Predictions are reported at most every
`CLASSIFIER_INTERVAL_MS` as `classifier` messages, and the summary gains
`classifier_agreement`, `classifier_median_ms`, and `classifier_model`. A model that fails
to load is reported once as a non-fatal `error` and the session continues without it.
"""

import asyncio
import base64
import json
import os
from contextlib import suppress
from dataclasses import asdict, replace
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic_ns, perf_counter_ns
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse

from secondhands.analysis.angles import features
from secondhands.analysis.dataset_report import dataset_report, session_total_ms
from secondhands.analysis.gait import Course
from secondhands.analysis.phase_classifier import DEFAULT_PTE_PATH as DEFAULT_PHASE_PTE
from secondhands.analysis.phase_classifier import (
    AgreementTracker,
    PhaseClassifier,
    QnnPhaseClassifier,
)
from secondhands.analysis.phase_features import DEFAULT_STRIDE, PhaseWindowBuilder
from secondhands.analysis.session import PROTOCOLS, Protocol, SessionAnalyzer
from secondhands.analysis.start_gesture import StartGesture, StopGesture
from secondhands.analysis.tug import TugThresholds
from secondhands.api.observability import EventLog, HardwareFeed, Metrics
from secondhands.capture.camera import CameraError
from secondhands.capture.cameras import list_cameras
from secondhands.perception.base import Keypoints
from secondhands.storage.db import SessionStore, validate_role_label

POSE_BACKEND_ENV = "SECONDHANDS_POSE_BACKEND"
POSE_MODEL_ENV = "SECONDHANDS_POSE_MODEL"
VIDEO_SOURCE_ENV = "SECONDHANDS_VIDEO_SOURCE"
DEMO_DIR_ENV = "SECONDHANDS_DEMO_DIR"
DEFAULT_POSE_BACKEND = "executorch-xnnpack"
POSE_INTERVAL_MS = 66  # about 15 Hz
PREVIEW_INTERVAL_MS = 200  # about 5 Hz when the UI asks for frames
PREVIEW_WIDTH = 480
PHASE_CLASSIFIER_ENV = "SECONDHANDS_PHASE_CLASSIFIER"
# Data-collection days: "1" saves a keypoint trace for every session, whatever the UI asks.
RECORD_TRACES_ENV = "SECONDHANDS_RECORD_TRACES"
# The team stats server's WebSocket (CPU, memory, GPU, NPU percent), e.g. ws://127.0.0.1:8790/stats.
HWSTATS_URL_ENV = "SECONDHANDS_HWSTATS_URL"
PHASE_BACKEND_ENV = "SECONDHANDS_PHASE_CLASSIFIER_BACKEND"
CLASSIFIER_PROTOCOLS = frozenset({"5xsts", "cs-30"})
# The tests the clinical lead specified, in the order the UI offers them. Other engine
# protocols (the squat counter) stay startable by id for development but are not listed.
CLINICAL_PROTOCOLS = (
    "5xsts",
    "cs-30",
    "step-2min",
    "balance-sbs",
    "balance-knee-lift",
    "balance-side-leg",
    "gait-4m",
    "tug",
)
CLASSIFIER_INTERVAL_MS = 200  # at most about 5 Hz
ALLOWED_ORIGINS = {"http://localhost:5173", "http://127.0.0.1:5173"} | {
    origin.strip()
    for origin in os.environ.get("SECONDHANDS_ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
}  # extra browser origins, e.g. the tailnet-only `tailscale serve` address


class VideoFileSource:
    """Frames from a video file on the file's own clock, like a live camera.

    Reading waits until the next frame is due; when perception falls behind, the frames
    the clock has passed are skipped, so timings match the recorded motion. The last
    frame is held once the file ends.
    """

    def __init__(self, path: Path):
        import cv2

        if not path.is_file():
            raise RuntimeError(f"Video source does not exist: {path}")
        self._capture = cv2.VideoCapture(str(path))
        if not self._capture.isOpened():
            raise RuntimeError("Cannot open the video source")
        self._fps = self._capture.get(cv2.CAP_PROP_FPS) or 30.0
        self._start = monotonic_ns() / 1e9
        self._index = 0
        self._last = None

    def read(self):
        from time import sleep

        import cv2

        due = self._start + self._index / self._fps
        now = monotonic_ns() / 1e9
        if now < due:
            sleep(due - now)
            now = due
        target = int((now - self._start) * self._fps)
        while self._index < target:  # drop frames the clock has passed
            self._capture.grab()
            self._index += 1
        ok, bgr = self._capture.read()
        self._index += 1
        if ok:
            self._last = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        elif self._last is None:
            raise RuntimeError("Cannot read a frame from the video source")
        return self._last

    def __exit__(self, *args):
        self._capture.release()


class KeypointFileSource:
    """Demo input: a keypoint JSONL trace replayed on its own clock instead of a camera.

    Each line is a `Keypoints` record with `captured_ms` (what `recognize-pose video`
    writes, or a synthetic trace). The pose model is skipped; `frame()` hands the
    recorded keypoints straight to the analysis. The last pose is held after the end.
    """

    runtime = "synthetic-replay"
    model = "synthetic trace"

    def __init__(self, path: Path):
        import json

        from secondhands.perception.base import Keypoints

        self.records = []
        for line in path.read_text().splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            keypoints = Keypoints.from_dict(record) if record.get("keypoints") else None
            self.records.append((float(record.get("captured_ms", 0.0)), keypoints))
        if not self.records:
            raise RuntimeError(f"Empty keypoint trace: {path}")
        self._t0 = self.records[0][0]
        self._start = monotonic_ns() / 1e9
        self._index = 0

    def read(self):
        """Return the keypoints due now, waiting for the next record if early."""
        from time import sleep

        if self._index < len(self.records):
            due = self._start + (self.records[self._index][0] - self._t0) / 1000
            now = monotonic_ns() / 1e9
            if now < due:
                sleep(due - now)
            elapsed_ms = (monotonic_ns() / 1e9 - self._start) * 1000 + self._t0
            while (
                self._index + 1 < len(self.records)
                and self.records[self._index + 1][0] <= elapsed_ms
            ):
                self._index += 1
            keypoints = self.records[self._index][1]
            self._index += 1
            return keypoints
        return self.records[-1][1]

    def __exit__(self, *args):
        return None


def draw_skeleton(keypoints, size=(640, 480)):
    """A plain stick figure for the preview when the input has no camera image."""
    import cv2
    import numpy as np

    width, height = keypoints.image_size if keypoints is not None else size
    canvas = np.full((height, width, 3), 24, dtype=np.uint8)
    if keypoints is None:
        return canvas
    points = [(int(x * width), int(y * height), c) for x, y, c in keypoints.joints]
    bones = [
        (5, 6),
        (5, 7),
        (7, 9),
        (6, 8),
        (8, 10),
        (5, 11),
        (6, 12),
        (11, 12),
        (11, 13),
        (13, 15),
        (12, 14),
        (14, 16),
        (0, 5),
        (0, 6),
    ]
    for a, b in bones:
        if points[a][2] > 0.3 and points[b][2] > 0.3:
            cv2.line(canvas, points[a][:2], points[b][:2], (90, 200, 230), 3)
    for x, y, c in points:
        if c > 0.3:
            cv2.circle(canvas, (x, y), 5, (240, 150, 60), -1)
    cv2.putText(
        canvas, "SYNTHETIC DEMO TRACE", (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (200, 200, 200), 2
    )
    return canvas


def pose_model_path() -> Path:
    from secondhands.perception.executorch_xnnpack import DEFAULT_MODEL_PATH

    return Path(os.environ.get(POSE_MODEL_ENV) or DEFAULT_MODEL_PATH)


class PoseCameraBackend:
    """The real camera plus the configured pose backend, all on the worker thread.

    `frame()` returns `(keypoints or None, captured_ms, image_size, preview)`, where
    `preview` is a base64 JPEG when `preview=True` and at most every
    `PREVIEW_INTERVAL_MS`, else `None`.
    """

    def __init__(self, preview: bool = False):
        self.preview = preview
        self.protocol_id: str | None = None
        self.synthetic = False
        self.camera = None
        self.pose = None
        self.runtime = "unavailable"
        self.model = "unavailable"
        self._last_preview_ms = -PREVIEW_INTERVAL_MS

    def _demo_file(self) -> Path | None:
        """`$SECONDHANDS_DEMO_DIR/<protocol>.{jsonl,mov,mp4}` when demo mode is on."""
        folder = os.environ.get(DEMO_DIR_ENV)
        if not folder or not self.protocol_id:
            return None
        for suffix in (".jsonl", ".mov", ".mp4"):
            candidate = Path(folder) / f"{self.protocol_id}{suffix}"
            if candidate.is_file():
                return candidate
        return None

    def open(self, index: int) -> float:
        from secondhands.capture.camera import Camera
        from secondhands.perception.base import load_backend

        demo = self._demo_file()
        if demo is not None and demo.suffix == ".jsonl":
            self.camera = KeypointFileSource(demo)
            self.synthetic = True
            self.runtime, self.model = KeypointFileSource.runtime, KeypointFileSource.model
            return 0.0
        name = os.environ.get(POSE_BACKEND_ENV) or DEFAULT_POSE_BACKEND
        options: dict[str, Any] = {}
        if name == "executorch-xnnpack":
            options["model_path"] = pose_model_path()
        elif name == "executorch-qnn-rtmpose":
            # The RTMPose backend reads SECONDHANDS_RTMPOSE_PTE, SECONDHANDS_QNN_STREAM_EXE,
            # and SECONDHANDS_QNN_SDK itself; SECONDHANDS_POSE_MODEL overrides the .pte.
            if os.environ.get(POSE_MODEL_ENV):
                options["pte_path"] = Path(os.environ[POSE_MODEL_ENV])
        elif os.environ.get(POSE_MODEL_ENV):
            options["bundle_path"] = Path(os.environ[POSE_MODEL_ENV])
        start = perf_counter_ns()
        self.pose = load_backend(name, **options)
        load_ms = (perf_counter_ns() - start) / 1e6
        self.runtime, self.model = self.pose.runtime, self.pose.model
        try:
            source = str(demo) if demo is not None else os.environ.get(VIDEO_SOURCE_ENV)
            self.camera = VideoFileSource(Path(source)) if source else Camera(index).__enter__()
        except BaseException:
            self.pose.close()
            self.pose = None
            raise
        return load_ms

    def frame(self):
        if self.synthetic:
            keypoints = self.camera.read()
            captured_ms = monotonic_ns() // 1_000_000
            rgb = draw_skeleton(keypoints) if self.preview else None
            size = keypoints.image_size if keypoints is not None else (640, 480)
            width, height = size
        else:
            rgb = self.camera.read()
            captured_ms = monotonic_ns() // 1_000_000
            keypoints = self.pose.infer(rgb)
            height, width = rgb.shape[:2]
        preview = None
        if (
            self.preview
            and rgb is not None
            and captured_ms - self._last_preview_ms >= PREVIEW_INTERVAL_MS
        ):
            import cv2

            self._last_preview_ms = captured_ms
            small = rgb
            if width > PREVIEW_WIDTH:
                small = cv2.resize(rgb, (PREVIEW_WIDTH, round(height * PREVIEW_WIDTH / width)))
            ok, encoded = cv2.imencode(
                ".jpg", cv2.cvtColor(small, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 70]
            )
            if ok:
                preview = base64.b64encode(encoded).decode("ascii")
        return keypoints, captured_ms, (width, height), preview

    def close(self) -> None:
        if self.camera is not None:
            with suppress(Exception):
                self.camera.__exit__(None, None, None)
            self.camera = None
        if self.pose is not None:
            with suppress(Exception):
                self.pose.close()
            self.pose = None


def load_phase_classifier():
    """The configured phase classifier, or `None` when none is configured.

    Raises when a configured model cannot be loaded, so the caller can report it.
    """
    backend = (os.environ.get(PHASE_BACKEND_ENV) or "xnnpack").strip().lower()
    configured = os.environ.get(PHASE_CLASSIFIER_ENV, "").strip()
    if configured.lower() in ("off", "0", "none", "false"):
        return None
    if backend == "qnn":
        return QnnPhaseClassifier()
    if backend != "xnnpack":
        raise ValueError(f"Unknown {PHASE_BACKEND_ENV} {backend!r}; use xnnpack or qnn")
    path = Path(configured) if configured else DEFAULT_PHASE_PTE
    if not configured and not path.is_file():
        return None
    classifier = PhaseClassifier(path)
    if not classifier.available:
        raise RuntimeError(classifier.reason)
    return classifier


class LivePhaseClassifier:
    """The phase classifier beside the rules during one attempt; never changes counts.

    `step(keypoints, t_ms, rule_phase)` feeds every analysed frame to the window builder,
    predicts every `stride` frames, and returns a `classifier` message at most every
    `CLASSIFIER_INTERVAL_MS`. The live agreement compares with the counter's current
    state, which lags the movement; `summary(events, reps)` scores the same predictions
    against the rules' event boundaries, as the replay CLI does.
    """

    def __init__(self, classifier, stride: int = DEFAULT_STRIDE):
        self.classifier = classifier
        self.stride = stride
        self.reset()

    def reset(self) -> None:
        self.builder = PhaseWindowBuilder(stride=self.stride)
        self.agreement = AgreementTracker(self.classifier, self.stride)
        self.frames = 0
        self.agreed = 0
        self.compared = 0
        self.last_sent_ms: float | None = None

    def step(self, keypoints: Keypoints | None, t_ms: float, rule_phase: str):
        window = self.builder.push(keypoints, t_ms)
        self.frames += 1
        if (self.frames - 1) % self.stride:
            return None
        before = len(self.classifier.forward_ms)
        prediction = self.classifier.predict(window)
        if prediction is None:
            return None
        label, probabilities = prediction
        valid = self.builder.valid
        self.agreement.frames.append((t_ms, valid, label))
        expected = rule_phase if valid else "invalid"
        if expected == "idle":
            expected = "seated"
        agrees = label == expected
        self.compared += 1
        self.agreed += agrees
        if self.last_sent_ms is not None and t_ms - self.last_sent_ms < CLASSIFIER_INTERVAL_MS:
            return None
        self.last_sent_ms = t_ms
        timings = self.classifier.forward_ms
        return {
            "type": "classifier",
            "t_ms": t_ms,
            "label": label,
            "confidence": round(max(probabilities), 3),
            "rule_phase": expected,
            "agrees": agrees,
            "agreement": round(self.agreed / self.compared, 3),
            "inference_ms": round(timings[-1], 3) if len(timings) > before else None,
            "runtime": self.classifier.runtime,
            "model": self.classifier.model,
        }

    def summary(self, events: list[dict[str, Any]], reps: list[dict[str, Any]]):
        result: dict[str, Any] = {
            "classifier_agreement": None,
            "classifier_median_ms": self.classifier.median_ms,
            "classifier_model": self.classifier.model,
            "classifier_runtime": self.classifier.runtime,
        }
        if self.agreement.frames:
            detail = self.agreement.summary(events, reps)
            result.update(
                {
                    "classifier_agreement": detail["agreement"],
                    "classifier_live_agreement": round(self.agreed / self.compared, 3),
                    "classifier_frames": detail["frames"],
                    "classifier_by_phase": detail["by_phase"],
                    "classifier_per_rep": detail["per_rep"],
                }
            )
        return result


def flat_thresholds(protocol: Protocol) -> dict[str, Any]:
    """The protocol's counter thresholds as one flat object of numbers."""
    current = getattr(protocol, protocol.thresholds_field)
    return current.flat() if isinstance(current, TugThresholds) else asdict(current)


def thresholds_for(
    protocol: Protocol, overrides: dict[str, Any] | None, course: dict[str, Any] | None = None
) -> Protocol:
    """A protocol with its counter thresholds and course replaced by validated overrides."""
    if course is not None:
        if protocol.course is None:
            raise ValueError("This protocol has no course")
        protocol = replace(protocol, course=Course.from_options(course, protocol.course))
    if not overrides:
        return protocol
    if not isinstance(overrides, dict):
        raise ValueError("Thresholds must be an object")
    field = protocol.thresholds_field
    current = getattr(protocol, field)
    allowed = flat_thresholds(protocol)
    clean: dict[str, Any] = {}
    for key, value in overrides.items():
        if key not in allowed:
            raise ValueError(f"Unknown threshold {key!r}")
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise ValueError(f"Threshold {key!r} must be a number")
        clean[key] = type(allowed[key])(value)
    updated = (
        current.with_overrides(clean)
        if isinstance(current, TugThresholds)
        else replace(current, **clean)
    )
    return replace(protocol, **{field: updated})


def protocol_description(protocol: Protocol) -> dict[str, Any]:
    return {
        "id": protocol.name,
        "exercise": protocol.exercise,
        "counter": protocol.counter,
        "variant": protocol.variant or None,
        "target_reps": protocol.target_reps,
        "window_s": protocol.window_s,
        "threshold_s": protocol.threshold_s,
        "thresholds": flat_thresholds(protocol),
        "course": asdict(protocol.course) if protocol.course is not None else None,
    }


def new_session_id() -> str:
    now = datetime.now(UTC)
    return f"s-{now.strftime('%Y%m%d-%H%M%S')}-{os.urandom(2).hex()}"


class _BrowserStalled(Exception):
    """The browser stopped reading the session's updates (send timed out)."""


def _camera_label(index: int) -> str:
    """The camera's name as the picker shows it, for messages."""
    try:
        cameras = list_cameras()
    except Exception:
        cameras = []
    return next((c["label"] for c in cameras if c["index"] == index), f"Camera {index}")


class TrackerSession:
    """One participant's attempt at one protocol. State lives on the event loop."""

    def __init__(
        self,
        protocol_id: str,
        participant_label: str,
        *,
        thresholds: dict[str, Any] | None = None,
        course: dict[str, Any] | None = None,
        baseline: dict[str, Any] | None = None,
        runtime: str = "unknown",
        model: str = "unknown",
        classifier=None,
        hands_free: bool = False,
        trace_dir: Path | None = None,
    ):
        if protocol_id not in PROTOCOLS:
            raise ValueError(f"Unknown protocol; choose one of {', '.join(sorted(PROTOCOLS))}")
        self.id = new_session_id()
        self.version = 1
        self.running = True
        self.participant_label = validate_role_label(participant_label)
        self.base_protocol = PROTOCOLS[protocol_id]
        self.protocol = thresholds_for(self.base_protocol, thresholds, course)
        self.baseline = baseline
        self.runtime, self.model = runtime, model
        self.started_at = datetime.now(UTC).isoformat(timespec="seconds")
        self.frame_id = 0
        self.last_pose_ms: float | None = None
        self.analyzer = self._new_analyzer()
        self.gesture = StartGesture() if hands_free else None
        self.trace_file: str | None = None
        self._trace = None
        if trace_dir is not None:
            trace_dir.mkdir(parents=True, exist_ok=True)
            self.trace_file = f"{self.id}.jsonl"
            self._trace = (trace_dir / self.trace_file).open("w", encoding="utf-8")
        self.stop_gesture = StopGesture() if hands_free else None
        self.classifier = (
            LivePhaseClassifier(classifier)
            if classifier is not None and protocol_id in CLASSIFIER_PROTOCOLS
            else None
        )

    def _new_analyzer(self) -> SessionAnalyzer:
        return SessionAnalyzer(self.protocol, self.id, baseline=self.baseline)

    @property
    def token(self):
        return self.id, self.version

    @property
    def thresholds(self) -> dict[str, Any]:
        return protocol_description(self.protocol)["thresholds"]

    @property
    def course(self) -> dict[str, Any] | None:
        return protocol_description(self.protocol)["course"]

    def status(self) -> dict[str, Any]:
        return {
            "session_id": self.id,
            "version": self.version,
            "protocol": self.protocol.name,
            "exercise": self.protocol.exercise,
            "variant": self.protocol.variant or None,
            "participant_label": self.participant_label,
            "target_reps": self.protocol.target_reps,
            "window_s": self.protocol.window_s,
            "target_s": self.protocol.threshold_s,
            "thresholds": self.thresholds,
            "course": self.course,
            "runtime": self.runtime,
            "model": self.model,
            "baseline": self.baseline,
            "hands_free": self.gesture is not None,
            "arming": self.gesture.state if self.gesture is not None else None,
        }

    def set_thresholds(
        self, overrides: dict[str, Any], course: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Replace the thresholds and restart the attempt; stale frames are discarded."""
        self.protocol = thresholds_for(self.base_protocol, overrides, course)
        self.version += 1
        self.last_pose_ms = None
        self.analyzer = self._new_analyzer()
        if self.classifier is not None:
            self.classifier.reset()
        return {"type": "thresholds", "attempt_reset": True, **self.status()}

    def cue(self) -> dict[str, Any]:
        """The operator's start cue for the timed up and go, at the last frame time."""
        return {**self.analyzer.cue(), "version": self.version}

    def stop(self) -> None:
        self.running = False
        self.version += 1
        self.close_trace()

    def close_trace(self) -> None:
        if self._trace is not None:
            with suppress(Exception):
                self._trace.close()
            self._trace = None

    def _write_trace(self, keypoints: Keypoints | None, captured_ms) -> None:
        """One JSONL line per frame: joints only, never pixels."""
        if self._trace is None:
            return
        record: dict[str, Any] = {"captured_ms": captured_ms, "version": self.version}
        if keypoints is not None:
            record.update(keypoints.to_dict())
        else:
            record["keypoints"] = None
        if self.gesture is not None and self.gesture.state != "go":
            record["arming"] = self.gesture.state
        try:
            self._trace.write(json.dumps(record) + "\n")
        except Exception:  # A full disk must not stop the test.
            self.close_trace()
            self.trace_file = None

    def accept(self, token, keypoints: Keypoints | None, captured_ms, image_size, preview):
        """Messages for one frame, or `None` when the frame belongs to an older attempt."""
        if not self.running or token != self.token:
            return None
        self.frame_id += 1
        self._write_trace(keypoints, captured_ms)
        stop = self.stop_gesture.step(keypoints, captured_ms) if self.stop_gesture else None
        if stop is not None:
            # The UI answers with `stop`, which stores the session as the button does.
            return [{**stop, "session_id": self.id, "version": self.version}]
        if self.gesture is not None and self.gesture.state != "go":
            return self._arming(keypoints, captured_ms, image_size, preview)
        events = self.analyzer.push(keypoints, captured_ms)
        messages: list[dict[str, Any]] = []
        if self.last_pose_ms is None or captured_ms - self.last_pose_ms >= POSE_INTERVAL_MS:
            self.last_pose_ms = captured_ms
            messages.append(self.pose_message(keypoints, captured_ms, image_size, preview))
        for event in events:
            messages.append({**event, "version": self.version})
        if self.classifier is not None:
            messages.extend(self._classify(keypoints, captured_ms))
        return messages

    def _arming(self, keypoints, captured_ms, image_size, preview) -> list[dict[str, Any]]:
        """Hands-free start: show the pose, watch for the raised hand, count down."""
        messages: list[dict[str, Any]] = []
        if self.last_pose_ms is None or captured_ms - self.last_pose_ms >= POSE_INTERVAL_MS:
            self.last_pose_ms = captured_ms
            messages.append(self.pose_message(keypoints, captured_ms, image_size, preview))
        change = self.gesture.step(keypoints, captured_ms)
        if change is None:
            return messages
        if change["state"] == "go":
            # The attempt starts at this frame: a fresh analyzer, so nothing seen while
            # waiting or counting down (the raised arm included) reaches the count or clock.
            self.analyzer = self._new_analyzer()
            if self.classifier is not None:
                self.classifier.reset()
        messages.append({**change, "session_id": self.id, "version": self.version})
        return messages

    def _classify(self, keypoints, captured_ms) -> list[dict[str, Any]]:
        """The classifier message for this frame, if due; a failure turns the model off."""
        try:
            result = self.classifier.step(keypoints, captured_ms, self.analyzer.counter.state)
        except Exception as exc:  # The rules carry on without the model.
            self.classifier = None
            return [
                {
                    "type": "error",
                    "fatal": False,
                    "status": 500,
                    "message": "Phase classifier stopped; the rules continue: "
                    f"{type(exc).__name__}",
                }
            ]
        if result is None:
            return []
        return [{**result, "session_id": self.id, "version": self.version}]

    def pose_message(self, keypoints, captured_ms, image_size, preview) -> dict[str, Any]:
        sample = features(keypoints, self.analyzer.min_confidence)
        angles = {
            name: round(sample[name], 1) if sample[name] is not None else None
            for name in ("left_knee", "right_knee", "trunk_lean")
        }
        angles["leg_drop"] = (
            round(sample["leg_drop"], 3) if sample["leg_drop"] is not None else None
        )
        message: dict[str, Any] = {
            "type": "pose",
            "session_id": self.id,
            "version": self.version,
            "frame_id": self.frame_id,
            "captured_ms": captured_ms,
            "inference_ms": round(keypoints.inference_ms, 1) if keypoints else None,
            "runtime": self.runtime,
            "model": self.model,
            "keypoints": None,
            "image_size": list(image_size),
            "angles": angles,
            "phase": self.analyzer.counter.state,
            "rep": len(self.analyzer.stands)
            if self.analyzer.signal == "leg_drop" and not self.analyzer.walking
            else self.analyzer.counter.reps,
            "person_confidence": 0.0,
        }
        if keypoints is not None:
            message.update(
                {
                    "keypoints": [
                        [round(x, 4), round(y, 4), round(c, 3)] for x, y, c in keypoints.joints
                    ],
                    "person_confidence": round(keypoints.person_confidence, 3),
                    "box": [round(v, 4) for v in keypoints.box] if keypoints.box else None,
                    "lock": keypoints.lock,
                }
            )
        if preview:
            message["preview"] = "data:image/jpeg;base64," + preview
        return message

    def summary(self) -> dict[str, Any]:
        summary = self.analyzer.summary()
        summary.update(
            {
                "participant_label": self.participant_label,
                "runtime": self.runtime,
                "model": self.model,
                "thresholds": self.thresholds,
                "course": self.course,
                "version": self.version,
                "trace_file": self.trace_file,
            }
        )
        if self.classifier is not None:
            summary.update(self.classifier.summary(self.analyzer.events, self.analyzer.reps))
        return summary


def _resources_message() -> dict[str, Any] | None:
    try:
        import psutil
    except ImportError:
        return None
    process = psutil.Process()
    return {
        "type": "resources",
        "cpu_percent": psutil.cpu_percent(interval=None),
        "process_cpu_percent": process.cpu_percent(interval=None),
        "process_rss_mb": round(process.memory_info().rss / 1_048_576, 1),
    }


def register_tracker(
    app: FastAPI,
    *,
    camera_owner: asyncio.Lock,
    backend_factory=PoseCameraBackend,
    classifier_factory=load_phase_classifier,
    store: SessionStore,
    resources: bool = True,
    metrics: Metrics | None = None,
    events: EventLog | None = None,
) -> None:
    """Add the tracker WebSocket and the sessions endpoints to an existing app."""
    metrics = metrics or Metrics()
    events = events or EventLog(store.path.parent / "logs")
    hardware = HardwareFeed(os.environ.get(HWSTATS_URL_ENV) or None)
    app.state.metrics, app.state.events, app.state.hardware = metrics, events, hardware

    @app.get("/api/metrics")
    async def get_metrics():
        """Live service health: the running session, frame rate, latency, counters."""
        hardware.ensure_started()
        return {**metrics.snapshot(busy=camera_owner.locked()), "hardware": hardware.snapshot()}

    @app.get("/api/logs")
    def get_logs(
        level: str | None = None,
        kind: str | None = None,
        session_id: str | None = None,
        q: str | None = None,
        after_id: int = 0,
        limit: int = 200,
    ):
        """Structured events, newest first; `level` is a minimum level."""
        return {
            "events": events.query(
                level=level,
                kind=kind,
                session_id=session_id,
                text=q,
                after_id=after_id,
                limit=max(1, min(limit, 1000)),
            ),
            "kinds": events.kinds(),
        }

    @app.get("/api/analysis")
    def get_analysis():
        """Automated summaries across every stored session."""
        return dataset_report(store.all_records())

    @app.get("/api/analysis/sessions.csv")
    def get_sessions_csv():
        """Every stored session as one CSV row, for spreadsheets and notebooks."""
        import csv
        import io

        from fastapi.responses import Response

        columns = [
            "session_id",
            "participant_label",
            "protocol",
            "started_at",
            "reps",
            "total_s",
            "reference_s",
            "difference_s",
            "quality",
            "flags",
            "median_inference_ms",
            "classifier_agreement",
            "frames",
            "frames_with_person",
            "trace_file",
            "note",
        ]
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(columns)
        for record in store.all_records():
            summary = record["summary"]
            total = session_total_ms(summary)
            reference = record.get("reference_ms")
            writer.writerow(
                [
                    record["id"],
                    record["participant_label"],
                    record["protocol"],
                    record["started_at"],
                    record["reps"],
                    None if total is None else round(total / 1000, 3),
                    None if reference is None else round(reference / 1000, 3),
                    None
                    if total is None or reference is None
                    else round((total - reference) / 1000, 3),
                    record["quality"],
                    ";".join(summary.get("flags") or []),
                    record["median_inference_ms"],
                    summary.get("classifier_agreement"),
                    summary.get("frames"),
                    summary.get("frames_with_person"),
                    record.get("trace_file"),
                    record.get("note"),
                ]
            )
        return Response(
            buffer.getvalue(),
            media_type="text/csv",
            headers={"content-disposition": 'attachment; filename="secondhands-sessions.csv"'},
        )

    @app.get("/api/protocols")
    def protocols():
        return [protocol_description(PROTOCOLS[pid]) for pid in CLINICAL_PROTOCOLS]

    @app.get("/api/tracker/status")
    def tracker_status():
        return {"busy": camera_owner.locked()}

    @app.get("/api/sessions")
    def list_sessions():
        return store.list_sessions()

    @app.get("/api/sessions/{session_id}")
    def get_session(session_id: str):
        record = store.get_session(session_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Unknown session")
        return record

    @app.get("/api/sessions/{session_id}/export")
    def export_session(session_id: str):
        record = store.export_session(session_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Unknown session")
        headers = {"Content-Disposition": f'attachment; filename="{session_id}.json"'}
        return JSONResponse(record, headers=headers)

    @app.post("/api/sessions/{session_id}/baseline")
    def post_baseline(session_id: str):
        try:
            return store.mark_baseline(session_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="Unknown session") from None

    @app.post("/api/sessions/{session_id}/review")
    async def post_review(session_id: str, body: dict):
        """Record a reviewer's decision.

        Body: `{"status": "accepted" | "rejected" | "needs_review" | null, "note": str}`.
        """
        try:
            if not store.set_review(session_id, body.get("status"), body.get("note", "")):
                raise HTTPException(status_code=404, detail="Unknown session")
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from None
        events.add(
            "info",
            "session_reviewed",
            f"Review: {body.get('status') or 'cleared'}",
            session_id=session_id,
            note=body.get("note") or None,
        )
        return {"ok": True}

    @app.get("/api/sessions/{session_id}/trace")
    def get_trace(session_id: str, max_frames: int = 1500):
        """The session's keypoint trace for replay, thinned to at most `max_frames` frames."""
        record = store.get_session(session_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Unknown session")
        name = record.get("trace_file")
        path = store.traces_dir / name if name else None
        if path is None or not path.exists():
            raise HTTPException(status_code=404, detail="No movement trace for this session")
        lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        step = max(1, -(-len(lines) // max(1, min(max_frames, 5000))))
        frames = []
        for line in lines[::step]:
            row = json.loads(line)
            frames.append(
                {
                    "t": row.get("captured_ms"),
                    "k": row.get("keypoints"),
                    "size": row.get("image_size"),
                    "arming": row.get("arming"),
                }
            )
        return {
            "session_id": session_id,
            "frames": frames,
            "total_frames": len(lines),
            "step": step,
        }

    @app.post("/api/sessions/delete")
    async def delete_sessions(body: dict):
        """Delete junk sessions: `{"ids": [...]}`. Their keypoint traces move to
        `traces/deleted/` rather than being destroyed, so a mistake can be undone."""
        ids = body.get("ids")
        if not isinstance(ids, list) or not ids or len(ids) > 500:
            raise HTTPException(status_code=422, detail="Give 1 to 500 session ids in `ids`")
        deleted = store.delete_sessions(ids)
        for row in deleted:
            if row.get("trace_file"):
                source = store.traces_dir / row["trace_file"]
                if source.exists():
                    target = store.traces_dir / "deleted"
                    target.mkdir(parents=True, exist_ok=True)
                    with suppress(OSError):
                        source.replace(target / row["trace_file"])
            events.add("warning", "session_deleted", "Session deleted", session_id=row["id"])
        return {"deleted": [row["id"] for row in deleted]}

    @app.post("/api/sessions/{session_id}/note")
    async def post_note(session_id: str, body: dict):
        try:
            if not store.set_note(session_id, body.get("note", "")):
                raise HTTPException(status_code=404, detail="Unknown session")
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from None
        return {"ok": True}

    @app.post("/api/sessions/{session_id}/reference")
    async def post_reference(session_id: str, body: dict):
        """A stopwatch time in seconds for validation; `null` clears it."""
        try:
            reference_ms = store.set_reference(session_id, body.get("seconds"))
        except KeyError:
            raise HTTPException(status_code=404, detail="Unknown session") from None
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from None
        return {"ok": True, "reference_ms": reference_ms}

    @app.websocket("/api/tracker")
    async def tracker_socket(ws: WebSocket):
        if ws.headers.get("origin") not in ALLOWED_ORIGINS:
            await ws.close(code=1008)
            return
        await ws.accept()
        from concurrent.futures import ThreadPoolExecutor

        executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="secondhands-tracker")
        loop = asyncio.get_running_loop()
        session: TrackerSession | None = None
        backend = None
        classifier = None
        producer: asyncio.Task | None = None
        monitor: asyncio.Task | None = None
        owns_camera = False
        last_stored: str | None = None
        send_lock = asyncio.Lock()

        async def send(payload):
            async with send_lock:
                await asyncio.wait_for(ws.send_json(payload), timeout=5)

        async def error(message, *, fatal=False, status=400):
            events.add(
                "error" if fatal or status >= 500 else "warning",
                "camera_busy" if status == 409 else "error",
                message,
                session_id=session.id if session else None,
                status=status,
            )
            with suppress(Exception):
                await send({"type": "error", "fatal": fatal, "status": status, "message": message})

        async def stream(current: TrackerSession):
            nonlocal producer
            try:
                while current.running:
                    token = current.token
                    result = await loop.run_in_executor(executor, backend.frame)
                    keypoints = result[0]
                    metrics.frame(
                        result[1],
                        keypoints.inference_ms if keypoints is not None else None,
                        keypoints is not None,
                    )
                    messages = current.accept(token, *result)
                    for message in messages or ():
                        if message.get("type") == "gesture":
                            events.add(
                                "info",
                                "gesture_stop",
                                "Both hands raised: stop requested",
                                session_id=current.id,
                            )
                        elif message.get("type") == "arming" and message.get("state") == "go":
                            events.add(
                                "info",
                                "hands_free_go",
                                "Raised hand seen: test started",
                                session_id=current.id,
                            )
                        try:
                            await send(message)
                        except TimeoutError as exc:
                            raise _BrowserStalled from exc
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                current.stop()
                # Free the camera first: the browser may never answer (a hidden tab, a
                # busy laptop, a dropped link), and closing a socket it no longer reads
                # can hang. Cleanup stores what was measured and releases the lock. It must
                # not cancel this task, which still tells the browser what happened.
                if producer is asyncio.current_task():
                    producer = None
                asyncio.ensure_future(finish(True))
                if isinstance(exc, _BrowserStalled):
                    metrics.count("browser_stalls")
                    events.add(
                        "warning",
                        "browser_stalled",
                        "The browser stopped reading updates for 5 s; session saved, camera freed",
                        session_id=current.id,
                    )
                else:
                    metrics.count("camera_failures")
                    events.add(
                        "error",
                        "camera_failure",
                        f"Frame loop stopped: {type(exc).__name__}: {exc}",
                        session_id=current.id,
                    )
                    with suppress(Exception):
                        await asyncio.wait_for(
                            error(
                                "Camera processing stopped. Check camera access and the "
                                "pose model.",
                                fatal=True,
                                status=500,
                            ),
                            timeout=5,
                        )
                with suppress(Exception):
                    await asyncio.wait_for(ws.close(code=1011), timeout=2)

        async def monitor_resources():
            try:
                while True:
                    message = _resources_message()
                    if message is None:
                        return
                    await send(message)
                    await asyncio.sleep(1)
            except asyncio.CancelledError:
                raise
            except Exception:
                return

        async def finish(store_session: bool):
            nonlocal backend, classifier, session, owns_camera, producer, monitor, last_stored
            current = session
            session = None  # claimed here, so a second, concurrent cleanup stores nothing
            if current:
                current.stop()
            tasks = [
                task for task in (producer, monitor) if task and task is not asyncio.current_task()
            ]
            for task in tasks:
                task.cancel()
            if tasks:
                # Cancelled children surface as results here, not as CancelledError.
                await asyncio.gather(*tasks, return_exceptions=True)
            producer = monitor = None
            session = None
            summary = None
            if current and store_session:
                summary = current.summary()
                last_stored = store.save_session(
                    summary,
                    participant_label=current.participant_label,
                    thresholds=current.thresholds,
                    events=current.analyzer.events,
                    started_at=current.started_at,
                    runtime=current.runtime,
                    model=current.model,
                    trace_file=current.trace_file,
                )
                summary["stored"] = True
            if current:
                metrics.session_ended(summary, stored=bool(store_session))
                total = session_total_ms(summary) if summary else None
                events.add(
                    "info",
                    "session_stop" if store_session else "session_discarded",
                    f"{current.protocol.name} ended"
                    + (
                        f": {summary.get('reps')} reps, quality {summary.get('quality')}"
                        if summary
                        else ""
                    ),
                    session_id=current.id,
                    participant=current.participant_label,
                    reps=(summary or {}).get("reps"),
                    quality=(summary or {}).get("quality"),
                    total_s=None if total is None else round(total / 1000, 2),
                    frames=(summary or {}).get("frames"),
                    trace_file=current.trace_file,
                )
            if backend:
                closing, backend = backend, None
                # A camera or NPU process stuck mid-frame keeps the executor busy; never
                # let that hold the camera lock forever.
                with suppress(Exception):
                    await asyncio.wait_for(
                        asyncio.shield(loop.run_in_executor(executor, closing.close)),
                        timeout=10,
                    )
            if classifier is not None:
                with suppress(Exception):
                    classifier.close()
                classifier = None
            if owns_camera:
                camera_owner.release()
                owns_camera = False
            return summary

        try:
            while True:
                timeout = None if session else 300
                raw = await asyncio.wait_for(ws.receive_text(), timeout=timeout)
                if len(raw) > 8192:
                    await ws.close(code=1009)
                    break
                try:
                    message = json.loads(raw)
                    if not isinstance(message, dict):
                        raise ValueError("Expected a command object")
                    command = message.get("type")
                    if command == "start":
                        if session or camera_owner.locked():
                            metrics.count("sessions_rejected_busy")
                            await error("Camera busy: another session is running.", status=409)
                            continue
                        index = message.get("camera_index", 0)
                        if type(index) is not int or not 0 <= index <= 10:
                            raise ValueError("Camera index must be an integer from 0 to 10")
                        protocol_id = str(message.get("protocol", "cs-30"))
                        label = message.get("participant_label", "P-A")
                        overrides = message.get("thresholds")
                        course = message.get("course")
                        if protocol_id not in PROTOCOLS:
                            raise ValueError("Unknown protocol")
                        validate_role_label(label)
                        thresholds_for(PROTOCOLS[protocol_id], overrides, course)
                        await camera_owner.acquire()
                        owns_camera = True
                        backend = backend_factory(preview=bool(message.get("preview", False)))
                        if hasattr(backend, "protocol_id"):
                            backend.protocol_id = protocol_id
                        try:
                            load_ms = await loop.run_in_executor(executor, backend.open, index)
                        except Exception as exc:
                            metrics.count("start_failures")
                            await finish(False)
                            if isinstance(exc, CameraError):
                                events.add("warning", "camera_no_picture", str(exc))
                                await error(
                                    f"{_camera_label(index)} gave no picture. It may be in "
                                    "use by another program, or not be a colour camera. "
                                    "Pick another camera in Clinic, then start again.",
                                    status=503,
                                )
                            else:
                                await error(
                                    "Cannot start the tracker. Check the camera index, camera "
                                    f"access, and the pose model ({POSE_MODEL_ENV}): "
                                    f"{type(exc).__name__}",
                                    status=503,
                                )
                            continue
                        classifier = None
                        classifier_error = None
                        if protocol_id in CLASSIFIER_PROTOCOLS:
                            try:
                                classifier = await loop.run_in_executor(
                                    executor, classifier_factory
                                )
                            except Exception as exc:
                                classifier_error = (
                                    "Phase classifier not loaded; the rules run alone "
                                    f"({PHASE_CLASSIFIER_ENV}): {type(exc).__name__}: {exc}"
                                )
                        session = TrackerSession(
                            protocol_id,
                            label,
                            thresholds=overrides,
                            course=course,
                            baseline=store.baseline_for(label, protocol_id),
                            runtime=getattr(backend, "runtime", "unknown"),
                            model=getattr(backend, "model", "unknown"),
                            classifier=classifier,
                            hands_free=bool(message.get("hands_free", False)),
                            trace_dir=store.traces_dir
                            if bool(message.get("record_trace", False))
                            or os.environ.get(RECORD_TRACES_ENV) == "1"
                            else None,
                        )
                        metrics.session_started(
                            session.id,
                            protocol_id,
                            label,
                            hands_free=session.gesture is not None,
                            trace=session.trace_file is not None,
                            runtime=session.runtime,
                        )
                        events.add(
                            "info",
                            "session_start",
                            f"{protocol_id} started for {label}",
                            session_id=session.id,
                            participant=label,
                            protocol=protocol_id,
                            runtime=session.runtime,
                            model=session.model,
                            load_ms=round(load_ms, 1),
                            hands_free=session.gesture is not None,
                            trace=session.trace_file,
                        )
                        await send(
                            {
                                "type": "started",
                                "model_load_ms": round(load_ms, 1),
                                **session.status(),
                            }
                        )
                        if classifier_error:
                            await error(classifier_error, status=503)
                        producer = asyncio.create_task(stream(session))
                        if resources:
                            monitor = asyncio.create_task(monitor_resources())
                    elif command == "stop":
                        summary = await finish(True)
                        if summary:
                            await send(summary)
                        await send({"type": "stopped", "session_id": last_stored})
                    elif command == "set_thresholds":
                        if not session or not session.running:
                            raise ValueError("Start a session first")
                        await send(
                            session.set_thresholds(
                                message.get("thresholds") or {}, message.get("course")
                            )
                        )
                    elif command == "cue":
                        if not session or not session.running:
                            raise ValueError("Start a session first")
                        await send(session.cue())
                    elif command == "mark_baseline":
                        if not last_stored:
                            raise ValueError("Stop a session before marking it as the baseline")
                        baseline = store.mark_baseline(last_stored)
                        await send({"type": "baseline", "session_id": last_stored, **baseline})
                    elif command == "note":
                        if not last_stored:
                            raise ValueError("Stop a session before adding a note")
                        store.set_note(last_stored, str(message.get("text", "")))
                        await send({"type": "noted", "session_id": last_stored})
                    elif command == "ping":
                        await send({"type": "pong"})
                    else:
                        raise ValueError("Unknown command")
                except (ValueError, TypeError, KeyError) as exc:
                    await error(f"Command rejected: {exc}")
        except (TimeoutError, WebSocketDisconnect, RuntimeError):
            pass
        finally:
            # A cancelled handler (test harness, server shutdown) must still store the
            # session, close the camera, and release the owner lock, so the cleanup runs
            # as its own task and is shielded from the cancellation.
            cleanup = asyncio.ensure_future(finish(True))
            try:
                await asyncio.shield(cleanup)
            except asyncio.CancelledError:
                pass
            with suppress(Exception):
                await ws.close()
            executor.shutdown(wait=False, cancel_futures=True)
