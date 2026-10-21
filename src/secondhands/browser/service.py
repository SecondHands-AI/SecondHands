"""The tracker service for the browser: the laptop's WebSocket and REST logic without a server.

The static GitHub Pages build of the tracker UI (`ui/`, `VITE_REPLAY=1`) runs this module
under Pyodide (CPython compiled to WebAssembly) in a Web Worker. The page opens the
person's camera and runs MediaPipe Pose Landmarker in place of the laptop's pose model on
the NPU; every frame's 33 landmarks come here, are mapped to COCO-17 exactly as the laptop's
MediaPipe backend maps them (`perception.mediapipe_pose`), and go through the same
`TrackerSession`, analysis engine, phase classifier weights (as a NumPy forward pass) and
SQLite `SessionStore` as on the laptop. Only the transport differs:

- `command(message, context)` takes one tracker WebSocket command (`start`, `stop`,
  `set_thresholds`, `cue`, `mark_baseline`, `note`, `ping`) and returns the messages the
  WebSocket would send. For `start`, `context` describes the browser pose model
  (`runtime`, `model`, `model_load_ms`), because the page opens the camera before calling.
- `frame(landmarks, captured_ms, image_size, inference_ms)` takes one camera frame's
  landmarks (33 `[x, y, visibility]`, or `None` when nobody is in view) and returns its
  messages.
- `request(method, path, query, body)` answers the `/api/...` endpoints the UI fetches
  (sessions, export, baseline, notes, review, traces, analysis, CSV, metrics, logs) as
  `{"status", "body", "content_type"}`.

The database and traces live under `data_dir`, which the worker keeps in the browser's
IndexedDB, so sessions stay on this device and nothing is uploaded.
"""

import json
from contextlib import suppress
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from urllib.parse import unquote

from secondhands.analysis.dataset_report import dataset_report, session_total_ms
from secondhands.analysis.phase_classifier import NumpyPhaseClassifier
from secondhands.analysis.session import PROTOCOLS
from secondhands.api.observability import EventLog, Metrics
from secondhands.api.tracker_session import (
    CLASSIFIER_PROTOCOLS,
    CLINICAL_PROTOCOLS,
    TrackerSession,
    delete_sessions,
    protocol_description,
    session_trace,
    sessions_csv,
    thresholds_for,
)
from secondhands.perception.base import Keypoints
from secondhands.perception.mediapipe_pose import joints_box, landmarks_to_joints
from secondhands.storage.db import SessionStore, validate_role_label

RUNTIME = "browser-mediapipe"
MODEL = "pose_landmarker_lite"


class BrowserService:
    """One browser tab's tracker service: one session at a time, one local store."""

    def __init__(
        self,
        data_dir: Path | str,
        *,
        classifier_weights: Path | str | None = None,
        record_traces: bool = True,
    ):
        data_dir = Path(data_dir)
        self.store = SessionStore(data_dir / "secondhands.sqlite")
        self.events = EventLog(data_dir / "logs")
        self.events.restore()
        self.metrics = Metrics()
        self.classifier_weights = Path(classifier_weights) if classifier_weights else None
        # Browser sessions exist for data collection, so every session keeps its keypoint
        # trace, as `SECONDHANDS_RECORD_TRACES=1` does on the laptop.
        self.record_traces = record_traces
        self.session: TrackerSession | None = None
        self.last_stored: str | None = None
        self.runtime, self.model = RUNTIME, MODEL

    # The tracker WebSocket -------------------------------------------------------------

    def error(self, message: str, *, fatal: bool = False, status: int = 400) -> dict[str, Any]:
        self.events.add(
            "error" if fatal or status >= 500 else "warning",
            "camera_busy" if status == 409 else "error",
            message,
            session_id=self.session.id if self.session else None,
            status=status,
        )
        return {"type": "error", "fatal": fatal, "status": status, "message": message}

    def command(
        self, message: dict[str, Any], context: dict[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        try:
            if not isinstance(message, dict):
                raise ValueError("Expected a command object")
            kind = message.get("type")
            if kind == "start":
                return self._start(message, context or {})
            if kind == "stop":
                summary = self.finish(True)
                return [
                    *([summary] if summary else []),
                    {"type": "stopped", "session_id": self.last_stored},
                ]
            if kind == "set_thresholds":
                if not self.session or not self.session.running:
                    raise ValueError("Start a session first")
                return [
                    self.session.set_thresholds(
                        message.get("thresholds") or {}, message.get("course")
                    )
                ]
            if kind == "cue":
                if not self.session or not self.session.running:
                    raise ValueError("Start a session first")
                return [self.session.cue()]
            if kind == "mark_baseline":
                if not self.last_stored:
                    raise ValueError("Stop a session before marking it as the baseline")
                baseline = self.store.mark_baseline(self.last_stored)
                return [{"type": "baseline", "session_id": self.last_stored, **baseline}]
            if kind == "note":
                if not self.last_stored:
                    raise ValueError("Stop a session before adding a note")
                self.store.set_note(self.last_stored, str(message.get("text", "")))
                return [{"type": "noted", "session_id": self.last_stored}]
            if kind == "ping":
                return [{"type": "pong"}]
            raise ValueError("Unknown command")
        except (ValueError, TypeError, KeyError) as exc:
            return [self.error(f"Command rejected: {exc}")]

    def _start(self, message: dict[str, Any], context: dict[str, Any]) -> list[dict[str, Any]]:
        if self.session:
            self.metrics.count("sessions_rejected_busy")
            return [self.error("Camera busy: another session is running.", status=409)]
        protocol_id = str(message.get("protocol", "cs-30"))
        label = message.get("participant_label", "P-A")
        overrides = message.get("thresholds")
        course = message.get("course")
        if protocol_id not in PROTOCOLS:
            raise ValueError("Unknown protocol")
        validate_role_label(label)
        thresholds_for(PROTOCOLS[protocol_id], overrides, course)
        self.runtime = str(context.get("runtime") or RUNTIME)
        self.model = str(context.get("model") or MODEL)
        load_ms = float(context.get("model_load_ms") or 0)
        classifier, classifier_error = None, None
        if protocol_id in CLASSIFIER_PROTOCOLS and self.classifier_weights is not None:
            try:
                classifier = NumpyPhaseClassifier(self.classifier_weights)
            except Exception as exc:
                classifier_error = (
                    f"Phase classifier not loaded; the rules run alone: {type(exc).__name__}: {exc}"
                )
        self.session = session = TrackerSession(
            protocol_id,
            label,
            thresholds=overrides,
            course=course,
            baseline=self.store.baseline_for(label, protocol_id),
            runtime=self.runtime,
            model=self.model,
            classifier=classifier,
            hands_free=bool(message.get("hands_free", False)),
            trace_dir=self.store.traces_dir
            if self.record_traces or bool(message.get("record_trace", False))
            else None,
        )
        self.metrics.session_started(
            session.id,
            protocol_id,
            label,
            hands_free=session.gesture is not None,
            trace=session.trace_file is not None,
            runtime=session.runtime,
        )
        self.events.add(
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
        out = [{"type": "started", "model_load_ms": round(load_ms, 1), **session.status()}]
        if classifier_error:
            out.append(self.error(classifier_error, status=503))
        return out

    def frame(
        self,
        landmarks: list[list[float]] | None,
        captured_ms: float,
        image_size: list[int],
        inference_ms: float,
    ) -> list[dict[str, Any]]:
        """Messages for one camera frame; nothing when no session is running."""
        session = self.session
        if session is None or not session.running:
            return []
        keypoints = None
        if landmarks:
            joints = landmarks_to_joints(
                [SimpleNamespace(x=x, y=y, visibility=v) for x, y, v in landmarks]
            )
            keypoints = Keypoints(
                joints=joints,
                image_size=(int(image_size[0]), int(image_size[1])),
                inference_ms=float(inference_ms),
                runtime=self.runtime,
                model=self.model,
                person_confidence=sum(c for _, _, c in joints) / len(joints),
                box=joints_box(joints),
            )
        self.metrics.frame(
            captured_ms, keypoints.inference_ms if keypoints else None, keypoints is not None
        )
        messages = session.accept(session.token, keypoints, captured_ms, tuple(image_size), None)
        for message in messages or ():
            if message.get("type") == "gesture":
                self.events.add(
                    "info",
                    "gesture_stop",
                    "Both hands raised: stop requested",
                    session_id=session.id,
                )
            elif message.get("type") == "arming" and message.get("state") == "go":
                self.events.add(
                    "info", "hands_free_go", "Raised hand seen: test started", session_id=session.id
                )
        return messages or []

    def finish(self, store_session: bool) -> dict[str, Any] | None:
        """End the running session, store it, and return its summary."""
        current, self.session = self.session, None
        if current is None:
            return None
        current.stop()
        summary = None
        if store_session:
            summary = current.summary()
            self.last_stored = self.store.save_session(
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
        self.metrics.session_ended(summary, stored=bool(store_session))
        total = session_total_ms(summary) if summary else None
        self.events.add(
            "info",
            "session_stop" if store_session else "session_discarded",
            f"{current.protocol.name} ended"
            + (
                f": {summary.get('reps')} reps, quality {summary.get('quality')}" if summary else ""
            ),
            session_id=current.id,
            participant=current.participant_label,
            reps=(summary or {}).get("reps"),
            quality=(summary or {}).get("quality"),
            total_s=None if total is None else round(total / 1000, 2),
            frames=(summary or {}).get("frames"),
            trace_file=current.trace_file,
        )
        return summary

    # The REST endpoints ----------------------------------------------------------------

    def request(
        self,
        method: str,
        path: str,
        query: dict[str, str] | None = None,
        body: Any = None,
    ) -> dict[str, Any]:
        query = query or {}
        try:
            result = self._route(method.upper(), path.rstrip("/"), query, body)
        except LookupError as error:
            return _reply({"detail": str(error.args[0]) if error.args else "Not found"}, 404)
        except ValueError as error:
            return _reply({"detail": str(error)}, 422)
        return result if isinstance(result, Reply) else _reply(result)

    def _route(self, method: str, path: str, query: dict[str, str], body: Any):
        parts = [unquote(part) for part in path.split("/") if part]
        if parts[:1] != ["api"]:
            raise LookupError("Not found")
        parts = parts[1:]
        body = body if isinstance(body, dict) else {}
        if method == "GET":
            if parts == ["health"]:
                return {"status": "ok", "scope": "browser build; simulated actions only"}
            if parts == ["metrics"]:
                return {**self.metrics.snapshot(busy=self.session is not None), "hardware": None}
            if parts == ["logs"]:
                return {
                    "events": self.events.query(
                        level=query.get("level"),
                        kind=query.get("kind"),
                        session_id=query.get("session_id"),
                        text=query.get("q"),
                        after_id=int(query.get("after_id") or 0),
                        limit=max(1, min(int(query.get("limit") or 200), 1000)),
                    ),
                    "kinds": self.events.kinds(),
                }
            if parts == ["analysis"]:
                return dataset_report(self.store.all_records())
            if parts == ["analysis", "sessions.csv"]:
                return _reply(
                    sessions_csv(self.store),
                    content_type="text/csv",
                    filename="secondhands-sessions.csv",
                )
            if parts == ["protocols"]:
                return [protocol_description(PROTOCOLS[pid]) for pid in CLINICAL_PROTOCOLS]
            if parts == ["tracker", "status"]:
                return {"busy": self.session is not None}
            if parts == ["sessions"]:
                return self.store.list_sessions()
            if len(parts) == 2 and parts[0] == "sessions":
                return _found(self.store.get_session(parts[1]))
            if len(parts) == 3 and parts[0] == "sessions" and parts[2] == "export":
                return _reply(
                    _found(self.store.export_session(parts[1])), filename=f"{parts[1]}.json"
                )
            if len(parts) == 3 and parts[0] == "sessions" and parts[2] == "trace":
                return session_trace(self.store, parts[1], int(query.get("max_frames") or 1500))
            if len(parts) == 3 and parts[0] == "sessions" and parts[2] == "trace.jsonl":
                # Browser only: the raw trace file, for the data-collection download.
                record = _found(self.store.get_session(parts[1]))
                name = record.get("trace_file")
                path = self.store.traces_dir / name if name else None
                if path is None or not path.exists():
                    raise LookupError("No movement trace for this session")
                return _reply(
                    path.read_text(encoding="utf-8"),
                    content_type="application/x-ndjson",
                    filename=name,
                )
        if method == "POST":
            if parts == ["sessions", "delete"]:
                return {"deleted": delete_sessions(self.store, body.get("ids"), self.events)}
            if len(parts) == 3 and parts[0] == "sessions":
                session_id, action = parts[1], parts[2]
                if action == "baseline":
                    try:
                        return self.store.mark_baseline(session_id)
                    except KeyError:
                        raise LookupError("Unknown session") from None
                if action == "review":
                    if not self.store.set_review(
                        session_id, body.get("status"), body.get("note", "")
                    ):
                        raise LookupError("Unknown session")
                    self.events.add(
                        "info",
                        "session_reviewed",
                        f"Review: {body.get('status') or 'cleared'}",
                        session_id=session_id,
                        note=body.get("note") or None,
                    )
                    return {"ok": True}
                if action == "note":
                    if not self.store.set_note(session_id, body.get("note", "")):
                        raise LookupError("Unknown session")
                    return {"ok": True}
                if action == "reference":
                    try:
                        reference_ms = self.store.set_reference(session_id, body.get("seconds"))
                    except KeyError:
                        raise LookupError("Unknown session") from None
                    return {"ok": True, "reference_ms": reference_ms}
        raise LookupError("Not found")

    def close(self) -> None:
        with suppress(Exception):
            self.finish(True)


class Reply(dict):
    """An endpoint's answer as `{"status", "body", "content_type", "filename"}`."""


def _found(record):
    if record is None:
        raise LookupError("Unknown session")
    return record


def _reply(
    body: Any,
    status: int = 200,
    *,
    content_type: str = "application/json",
    filename: str | None = None,
) -> Reply:
    """One HTTP-like answer; JSON bodies are serialized here so the worker passes text."""
    text = (
        body if isinstance(body, str) and content_type != "application/json" else json.dumps(body)
    )
    return Reply(status=status, body=text, content_type=content_type, filename=filename)
