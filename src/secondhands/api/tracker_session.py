"""One tracker session over keypoints: the analysis engine without a camera or a web server.

`TrackerSession` takes one frame's `Keypoints` at a time (`accept`) and returns the contract
messages the tracker WebSocket sends (`pose`, `phase`, `stand`, `rep_event`, `arming`,
`gesture`, `classifier`, ...). It needs only the standard library, NumPy and
`secondhands.analysis`, so the same code runs in the laptop service
(`api/tracker.py`, which adds the camera, the pose backend and FastAPI) and in the browser
under Pyodide (`browser/service.py`, fed by MediaPipe in the page).

The helpers below (`sessions_csv`, `session_trace`, `delete_sessions`) are the bodies of
the sessions endpoints, shared by both for the same reason.
"""

import csv
import io
import json
import os
from contextlib import suppress
from dataclasses import asdict, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from secondhands.analysis.angles import features
from secondhands.analysis.dataset_report import session_total_ms
from secondhands.analysis.gait import Course
from secondhands.analysis.phase_classifier import AgreementTracker
from secondhands.analysis.phase_features import DEFAULT_STRIDE, PhaseWindowBuilder
from secondhands.analysis.session import PROTOCOLS, Protocol, SessionAnalyzer
from secondhands.analysis.start_gesture import StartGesture, StopGesture
from secondhands.analysis.tug import TugThresholds
from secondhands.perception.base import Keypoints
from secondhands.storage.db import SessionStore, validate_role_label

POSE_INTERVAL_MS = 66  # about 15 Hz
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
SESSION_CSV_COLUMNS = (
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
)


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


def sessions_csv(store: SessionStore) -> str:
    """Every stored session as one CSV row, for spreadsheets and notebooks."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(SESSION_CSV_COLUMNS)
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
    return buffer.getvalue()


def session_trace(store: SessionStore, session_id: str, max_frames: int = 1500) -> dict[str, Any]:
    """The session's keypoint trace for replay, thinned to at most `max_frames` frames.

    Raises `LookupError` with a message for an unknown session or a session without a trace.
    """
    record = store.get_session(session_id)
    if record is None:
        raise LookupError("Unknown session")
    name = record.get("trace_file")
    path = store.traces_dir / name if name else None
    if path is None or not path.exists():
        raise LookupError("No movement trace for this session")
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
    return {"session_id": session_id, "frames": frames, "total_frames": len(lines), "step": step}


def delete_sessions(store: SessionStore, ids: Any, events=None) -> list[str]:
    """Delete junk sessions. Their keypoint traces move to `traces/deleted/` rather than
    being destroyed, so a mistake can be undone. Raises `ValueError` for a bad `ids`."""
    if not isinstance(ids, list) or not ids or len(ids) > 500:
        raise ValueError("Give 1 to 500 session ids in `ids`")
    deleted = store.delete_sessions(ids)
    for row in deleted:
        if row.get("trace_file"):
            source = store.traces_dir / row["trace_file"]
            if source.exists():
                target = store.traces_dir / "deleted"
                target.mkdir(parents=True, exist_ok=True)
                with suppress(OSError):
                    source.replace(target / row["trace_file"])
        if events is not None:
            events.add("warning", "session_deleted", "Session deleted", session_id=row["id"])
    return [row["id"] for row in deleted]
