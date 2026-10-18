"""The /api/tracker WebSocket: one attempt at a time, one capture owner, bounded inference.

Engine and attempt state live on the event loop. Camera reads, inference, JPEG writes and
SQLite writes run on this connection's single worker thread, so there is never more than one
inference job and the camera is only closed after pending work has finished.
"""

import asyncio
import base64
import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from importlib.metadata import version
from uuid import uuid4

from fastapi import WebSocket, WebSocketDisconnect

from secondhands.analysis.engine import EngineError, FiveStandEngine, Sample
from secondhands.protocols import ProtocolError, load
from secondhands.storage.db import now_iso
from secondhands.storage.media import Recorder

IDLE_TIMEOUT_S = 60
MAX_MESSAGE_BYTES = 8192
DEFAULT_PROTOCOL = "5xsts"


def default_tracker_backend(source):
    """Lazy construction so tests and replay never import camera or model libraries."""
    if source == "replay":
        from secondhands.perception.replay import ReplayBackend

        return ReplayBackend()
    from secondhands.perception.camera_backend import CameraPoseBackend

    return CameraPoseBackend()


class Attempt:
    """One opened attempt: identity, consent, engine, recorder, and the record it produces."""

    def __init__(self, backend, protocol, participant, record, media_root):
        self.id = uuid4().hex
        self.created_at = now_iso()
        self.backend = backend
        self.protocol = protocol
        self.participant = participant
        self.record = record
        self.engine = FiveStandEngine(protocol)
        self.recorder = Recorder(media_root, self.id) if record else None
        self.latest_frame = None  # (frame_id, jpeg bytes or None)
        self.reference_images = {}
        self.recording = None

    @property
    def source(self):
        return self.backend.source

    def stage(self):
        references = self.engine.references
        if self.engine.state == "running":
            return "running"
        if "seated" in references and "standing" not in references:
            return "standing"
        return "seated"

    def reference_view(self, reference):
        view = dict(reference)
        view["source"] = self.source
        view["keypoints"] = [list(p) for p in reference["keypoints"]] if self.record else []
        position = reference["position"]
        view["image_url"] = (
            f"/api/sessions/{self.id}/references/{position}.jpg"
            if position in self.reference_images
            else None
        )
        return view

    def document(self):
        record = self.engine.record()
        outcome = record["outcome"] or "INTERRUPTED"
        reasons = record["reasons"] or ["Attempt in progress"]
        recording = None
        if self.recording:
            recording = {"url": f"/api/sessions/{self.id}/frames", **self.recording}
        trace = []
        for point in record["trace"]:
            point = dict(point)
            if not self.record:
                point.pop("keypoints", None)
            trace.append(point)
        return {
            "schema_version": 1,
            "software_version": version("secondhands"),
            "analysis_version": "5xsts-rules-1",
            "session_id": self.id,
            "created_at": self.created_at,
            "participant": self.participant,
            "protocol_id": self.protocol.id,
            "protocol_version": self.protocol.version,
            "source": self.source,
            "exercise": self.protocol.id,
            "reps": record["reps"],
            "cycles": record["cycles"],
            "outcome": outcome,
            "completion_ms": record["completion_ms"],
            "elapsed_ms": record["elapsed_ms"],
            "median_rep_ms": record["median_rep_ms"],
            "form_score": None,
            "reasons": reasons,
            "quality": record["quality"],
            "runtime": self.backend.runtime,
            "model": self.backend.model,
            "model_provenance": getattr(self.backend, "provenance", {}),
            "recorded": bool(self.recording or self.reference_images),
            "review_status": "pending",
            "baseline": False,
            "protocol": record["protocol"],
            "references": [self.reference_view(r) for r in record["references"]],
            "events": [self.event_message(e) for e in record["events"]],
            "trace": trace,
            "observations": record["observations"],
            "review": {"notes": "", "decisions": {}, "manual_observations": []},
            "review_history": [],
            "recording": recording,
            "baseline_summary": None,
            "cue_ms": record["cue_ms"],
            "consent": {"recording": self.record, "scope": "clinical review only"},
        }

    def event_message(self, event):
        return {"type": "rep_event", "session_id": self.id, **event}


def _check_open(message):
    source = message.get("source")
    if source not in ("camera", "replay"):
        raise EngineError("Source must be camera or replay")
    index = message.get("camera_index", 0)
    if type(index) is not int or not 0 <= index <= 10:
        raise EngineError("Camera index must be an integer from 0 to 10")
    record = message.get("record", False)
    if type(record) is not bool:
        raise EngineError("Recording consent must be true or false")
    participant = message.get("participant", "Participant")
    if not isinstance(participant, str) or not participant.strip() or len(participant) > 80:
        raise EngineError("Participant must be a short role label")
    return source, index, record, participant.strip()


async def tracker_socket(
    ws: WebSocket, *, origins, camera_owner, backend_factory, store, media_root
):
    if ws.headers.get("origin") not in origins:
        await ws.close(code=1008)
        return
    await ws.accept()
    executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="secondhands-tracker")
    loop = asyncio.get_running_loop()
    send_lock = asyncio.Lock()
    attempt = None
    opening_backend = None
    pending = None
    owns_camera = False
    finalizing = False
    finalize_task = None
    protocol = load(DEFAULT_PROTOCOL)

    async def send(payload):
        async with send_lock:
            await asyncio.wait_for(ws.send_json(payload), timeout=5)

    async def error(message, fatal=False):
        with suppress(Exception):
            await send({"type": "error", "message": message, "fatal": fatal})

    async def run(function, *args):
        return await loop.run_in_executor(executor, function, *args)

    async def finalize(outcome, reason):
        """End, persist and release the current attempt; emit its summary."""
        nonlocal attempt, pending, owns_camera, finalizing, finalize_task
        current, attempt = attempt, None
        if current is None:
            if finalize_task is not None and asyncio.current_task() is not pending:
                await asyncio.shield(finalize_task)
            return
        finalizing = True
        # Run as its own task so a cancelled handler (client gone) still closes the camera,
        # writes the record and releases the owner.
        caller_is_pending = pending is asyncio.current_task()
        task = asyncio.ensure_future(_finalize(current, outcome, reason, caller_is_pending))
        finalize_task = task
        task.add_done_callback(lambda _: _clear_finalizing())
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            if not task.done():
                await asyncio.shield(task)
            raise

    def _clear_finalizing():
        nonlocal finalizing
        finalizing = False

    async def _finalize(current, outcome, reason, caller_is_pending):
        nonlocal pending, owns_camera
        backend = current.backend
        media_failed = False
        saved = False
        try:
            if current.engine.state != "ended":
                current.engine.end(backend.now_ms(), outcome, reason)
            if pending and not pending.done() and not caller_is_pending:
                with suppress(Exception):
                    await asyncio.shield(pending)
            pending = None
            if current.recorder is not None:
                try:
                    current.recording = await asyncio.shield(run(current.recorder.finish))
                except Exception:
                    media_failed = True
            document = current.document()
            if media_failed:
                document["reasons"].append("Recorded evidence could not be finalized")
                document["quality"]["valid"] = False
                document["quality"]["reasons"].append("Evidence storage failed")
            await asyncio.shield(run(store.save, document))
            saved = True
        except Exception:
            await error(
                "The assessment could not be saved. Check local disk space and retry.", True
            )
        finally:
            with suppress(Exception):
                await asyncio.shield(run(backend.close))
            if owns_camera:
                camera_owner.release()
                owns_camera = False
            store.active_sessions.discard(current.id)
        if saved:
            if media_failed:
                await error(
                    "Measurements were saved, but recorded evidence could not be finalized."
                )
            with suppress(Exception):
                await send({"type": "session_summary", **summary_fields(document)})
        else:
            with suppress(Exception):
                await ws.close(code=1011)

    async def produce(current):
        nonlocal pending
        backend = current.backend
        try:
            frame = await run(backend.frame)
        except Exception as failure:
            if attempt is current:
                outcome = "INCOMPLETE" if current.engine.state == "running" else "INTERRUPTED"
                await error(f"Capture failed: {safe_text(failure)}", fatal=True)
                await finalize(outcome, "Capture failed; the attempt could not continue")
            return
        if attempt is not current or current.engine.state == "ended":
            with suppress(Exception):
                await send({"type": "discarded"})
            return
        if current.engine.cue_ms is not None and frame.captured_ms < current.engine.cue_ms:
            await send({"type": "discarded"})
            return
        try:
            pose, events = current.engine.observe(
                Sample(
                    frame.frame_id, frame.captured_ms, frame.keypoints, frame.width, frame.height
                )
            )
        except ValueError:
            await error(
                "Invalid pose data ended this attempt. Check the selected pose backend.", True
            )
            await finalize("INCOMPLETE", "Pose backend returned invalid data")
            return
        current.latest_frame = (frame.frame_id, frame.jpeg)
        cue_ms = current.engine.cue_ms
        if (
            current.recorder is not None
            and cue_ms is not None
            and frame.jpeg
            and attempt is current
        ):
            # Frame time is its own capture time relative to the cue, never the inference time.
            try:
                await run(
                    current.recorder.write_frame,
                    frame.frame_id,
                    frame.captured_ms - cue_ms,
                    frame.jpeg,
                )
            except Exception:
                await error("Recording stopped. Check local disk space before trying again.", True)
                await finalize("INCOMPLETE", "Recording storage failed")
                return
        if attempt is not current:
            with suppress(Exception):
                await send({"type": "discarded"})
            return
        await send(
            {
                "type": "pose",
                "session_id": current.id,
                "inference_ms": frame.inference_ms,
                "runtime": backend.runtime,
                "model": backend.model,
                "preview": base64.b64encode(frame.jpeg).decode("ascii") if frame.jpeg else None,
                "source": current.source,
                **pose,
            }
        )
        for event in events:
            await send(current.event_message(event))
        if current.engine.state == "ended":
            await finalize(None, None)

    async def handle(message):
        nonlocal attempt, pending, owns_camera, protocol, opening_backend
        command = message.get("type")
        if command == "ping":
            await send({"type": "pong"})
        elif command == "open":
            if attempt is not None or finalizing:
                raise EngineError("Stop the current attempt before opening another")
            source, index, record, participant = _check_open(message)
            protocol_id = message.get("protocol_id", protocol.id)
            selected = load(protocol_id, protocol.overrides if protocol_id == protocol.id else None)
            if source == "camera":
                if camera_owner.locked():
                    raise EngineError("The camera is in use by another session")
                await camera_owner.acquire()
                owns_camera = True
            backend = None
            try:
                backend = backend_factory(source)
                opening_backend = backend
                await run(backend.open, index)
            except FileNotFoundError as failure:
                await release_backend(backend)
                raise EngineError(safe_text(failure)) from None
            except (RuntimeError, ValueError) as failure:
                await release_backend(backend)
                raise EngineError(safe_text(failure)) from None
            except Exception:
                await release_backend(backend)
                raise EngineError(
                    f"Cannot open camera {index}. Check the camera index and allow camera "
                    "access for this terminal."
                ) from None
            attempt = Attempt(backend, selected, participant, record, media_root)
            opening_backend = None
            store.active_sessions.add(attempt.id)
            backend.set_stage(attempt.stage())
            await run(store.save, attempt.document())
            await send(
                {
                    "type": "opened",
                    "session_id": attempt.id,
                    "source": source,
                    "protocol": selected.to_dict(),
                    "runtime": backend.runtime,
                    "model": backend.model,
                    "record": record,
                }
            )
        elif command == "select_protocol":
            selected = load(message.get("id"), message.get("overrides"))
            if attempt is not None:
                await finalize("INTERRUPTED", "Protocol changed before the attempt finished")
            protocol = selected
            await send({"type": "protocol_selected", "protocol": selected.to_dict()})
        elif attempt is None:
            if finalizing and command in ("frame", "stop", "pause"):
                await send({"type": "busy"})
            else:
                raise EngineError("Open an attempt first")
        elif command == "frame":
            if pending and not pending.done():
                await send({"type": "busy"})
            else:
                pending = asyncio.create_task(produce(attempt))
        elif command == "capture_reference":
            current = attempt
            position = message.get("position")
            reference = current.engine.capture_reference(position, current.backend.now_ms())
            latest = current.latest_frame
            if current.record and latest and latest[0] == reference["frame_id"] and latest[1]:
                saved = await run(current.recorder.save_reference, position, latest[1])
                if saved:
                    current.reference_images[position] = saved
            current.backend.set_stage(current.stage())
            await send({"type": "reference", "reference": current.reference_view(reference)})
        elif command == "start":
            current = attempt
            cue_ms = current.engine.start(current.backend.now_ms())
            current.backend.set_stage("running", cue_ms)
            await run(store.save, current.document())
            await send({"type": "started", "session_id": current.id, "cue_ms": cue_ms})
        elif command == "stop":
            await finalize("INTERRUPTED", "Stopped by the operator")
        elif command == "pause":
            await finalize("INTERRUPTED", "Paused by the operator; the clock does not freeze")
        else:
            raise EngineError("Unknown command")

    async def release_backend(backend):
        nonlocal owns_camera, opening_backend
        if backend is not None:
            with suppress(Exception):
                await run(backend.close)
        opening_backend = None
        if owns_camera:
            camera_owner.release()
            owns_camera = False

    try:
        while True:
            try:
                raw = await asyncio.wait_for(ws.receive_text(), timeout=IDLE_TIMEOUT_S)
            except TimeoutError:
                await finalize("INTERRUPTED", "Connection idle; the attempt was closed")
                break
            if len(raw) > MAX_MESSAGE_BYTES:
                await finalize("INTERRUPTED", "Oversized command; the connection was closed")
                await ws.close(code=1009)
                break
            try:
                message = json.loads(raw)
                if not isinstance(message, dict):
                    raise EngineError("Expected a command object")
                await handle(message)
            except (EngineError, ProtocolError) as failure:
                await error(str(failure))
            except (ValueError, TypeError):
                await error("Command rejected; check the command fields")
            except (WebSocketDisconnect, RuntimeError, asyncio.CancelledError):
                raise
            except Exception as failure:
                await error(f"Internal failure: {safe_text(failure)}", fatal=True)
                await finalize("INTERRUPTED", "Internal failure ended the attempt")
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:

        async def cleanup():
            try:
                await finalize("INTERRUPTED", "Connection closed before the attempt finished")
            finally:
                if opening_backend is not None or owns_camera:
                    await release_backend(opening_backend)

        closing = asyncio.ensure_future(cleanup())
        closing.add_done_callback(lambda _: executor.shutdown(wait=False))
        with suppress(BaseException):
            await asyncio.shield(closing)
        with suppress(Exception):
            await ws.close()


def safe_text(failure):
    """Error text without local paths: keep the message, drop anything that looks like a path."""
    text = str(failure) or failure.__class__.__name__
    words = [w for w in text.split() if "\\" not in w and not (len(w) > 2 and w[1] == ":")]
    return " ".join(words)[:300]


def summary_fields(document):
    from secondhands.storage.db import summary_of

    return summary_of(document)
