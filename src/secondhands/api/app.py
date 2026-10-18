"""Loopback-only exploration API with explicit camera ownership and bounded work."""

import asyncio
import json
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect

from .backend import CameraBackend
from .session import DashboardSession

DEFAULT_PORT = 8765
UI_PORT = 5173
DEFAULT_STORE = Path("data/secondhands.sqlite")
DEFAULT_MEDIA = Path("data/media")


def api_port():
    value = os.environ.get("SECONDHANDS_API_PORT", "")
    try:
        port = int(value) if value else DEFAULT_PORT
    except ValueError:
        port = DEFAULT_PORT
    return port if 1 <= port <= 65535 else DEFAULT_PORT


def allowed_origins(port=None):
    """Loopback origins for the Vite dev server and the configured API port, plus any extras."""
    ports = {UI_PORT, port or api_port()}
    origins = {f"http://{host}:{p}" for host in ("localhost", "127.0.0.1") for p in ports}
    extra = os.environ.get("SECONDHANDS_ALLOWED_ORIGINS", "")
    origins.update(o.strip() for o in extra.split(",") if o.strip())
    return origins


ALLOWED_ORIGINS = allowed_origins()


def create_app(
    backend_factory=CameraBackend,
    tracker_backend_factory=None,
    store_path=None,
    media_dir=None,
    port=None,
):
    """Build the service. Tests pass fake backends and a temporary store path."""
    from secondhands.storage.db import Store

    from .sessions import build_router
    from .tracker import default_tracker_backend, tracker_socket

    origins = allowed_origins(port)
    store = Store(store_path or DEFAULT_STORE)
    media_root = Path(media_dir or DEFAULT_MEDIA)
    tracker_factory = tracker_backend_factory or default_tracker_backend
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    camera_owner = asyncio.Lock()
    app.include_router(build_router(store, media_root, origins))

    @app.get("/api/health")
    def health():
        return {"status": "ok", "scope": "local 5xSTS assessment and recognition exploration"}

    @app.websocket("/api/tracker")
    async def tracker(ws: WebSocket):
        await tracker_socket(
            ws,
            origins=origins,
            camera_owner=camera_owner,
            backend_factory=tracker_factory,
            store=store,
            media_root=media_root,
        )

    @app.websocket("/api/session")
    async def session_socket(ws: WebSocket):
        if ws.headers.get("origin") not in origins:
            await ws.close(code=1008)
            return
        await ws.accept()
        executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="secondhands-camera")
        loop = asyncio.get_running_loop()
        session = None
        backend = None
        pending = None
        owns_camera = False
        send_lock = asyncio.Lock()

        async def send(payload):
            async with send_lock:
                await asyncio.wait_for(ws.send_json(payload), timeout=5)

        async def close_camera():
            nonlocal backend, session, owns_camera, pending
            if session:
                session.stop()
            if pending:
                with suppress(Exception):
                    await asyncio.shield(pending)
                pending = None
            if backend:
                await asyncio.shield(loop.run_in_executor(executor, backend.close))
                backend = None
            if owns_camera:
                camera_owner.release()
                owns_camera = False
            session = None

        async def produce(current, token):
            try:
                result = await loop.run_in_executor(executor, backend.frame)
                envelope = current.accept(token, *result)
                await send(envelope or {"type": "discarded"})
            except Exception:
                current.stop()
                with suppress(Exception):
                    await send(
                        {
                            "type": "error",
                            "fatal": True,
                            "message": "Camera processing stopped. Check camera access and models.",
                        }
                    )
                with suppress(Exception):
                    await ws.close(code=1011)

        try:
            while True:
                raw = await asyncio.wait_for(ws.receive_text(), timeout=30)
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
                            raise ValueError("A camera session is already running")
                        index = message.get("camera_index", 0)
                        if type(index) is not int or not 0 <= index <= 10:
                            raise ValueError("Camera index must be an integer from 0 to 10")
                        await camera_owner.acquire()
                        owns_camera = True
                        backend = backend_factory()
                        try:
                            load_ms = await loop.run_in_executor(executor, backend.open, index)
                        except Exception:
                            await close_camera()
                            raise ValueError(
                                "Cannot start camera. Download MediaPipe models, check the camera "
                                "index, and allow camera access for this terminal."
                            ) from None
                        session = DashboardSession()
                        await send(
                            {"type": "started", "model_load_ms": load_ms, **session.status()}
                        )
                    elif command == "stop":
                        await close_camera()
                        await send({"type": "stopped"})
                    elif not session or not session.running:
                        raise ValueError("Start the camera first")
                    elif command == "frame":
                        if pending and not pending.done():
                            await send({"type": "busy"})
                        else:
                            pending = asyncio.create_task(produce(session, session.token))
                    elif command == "configure":
                        session.configure(
                            message.get("mapping", {}), message.get("simulate", False)
                        )
                        await send({"type": "configured", **session.status()})
                    elif command == "calibrate":
                        session.calibrate(message.get("label"))
                        await send({"type": "calibrating", **session.status()})
                    elif command == "cancel":
                        session.cancel()
                        await send({"type": "cancelled", **session.status()})
                    elif command == "compare":
                        await send(session.compare())
                    else:
                        raise ValueError("Unknown command")
                except (ValueError, TypeError):
                    # Avoid reflecting arbitrary objects, paths or oversized input to the UI.
                    await send(
                        {
                            "type": "error",
                            "fatal": False,
                            "message": "Command rejected. Check camera availability, model "
                            "downloads, current frame, and experiment settings.",
                        }
                    )
        except (TimeoutError, WebSocketDisconnect, RuntimeError):
            pass
        finally:
            await close_camera()
            with suppress(Exception):
                await ws.close()
            executor.shutdown(wait=False, cancel_futures=True)

    return app


app = create_app()
