"""Session records, review, export, baseline, deletion and session-scoped media routes."""

import json
from math import isfinite

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse

from secondhands.protocols import list_protocols
from secondhands.storage import media
from secondhands.storage.db import now_iso

MAX_NOTES = 20000
MAX_MANUAL = 200


def _session_id(session_id):
    if not media.SESSION_ID.fullmatch(session_id or ""):
        raise HTTPException(404, "Unknown session")
    return session_id


def _require_origin(request: Request, origins):
    origin = request.headers.get("origin")
    if origin is not None and origin not in origins:
        raise HTTPException(403, "Cross-origin mutation rejected")


def _check_review(body, document):
    if not isinstance(body, dict):
        raise HTTPException(422, "Review must be an object")
    notes = body.get("notes", "")
    if not isinstance(notes, str) or len(notes) > MAX_NOTES:
        raise HTTPException(422, "notes must be a string")
    decisions = body.get("decisions", {})
    if not isinstance(decisions, dict):
        raise HTTPException(422, "decisions must be an object")
    known = {e["id"] for e in document["events"]} | {o["id"] for o in document["observations"]}
    for key, value in decisions.items():
        if key not in known:
            raise HTTPException(422, "decisions refer to an unknown event")
        if value not in ("confirmed", "dismissed"):
            raise HTTPException(422, "decisions must be confirmed or dismissed")
    manual = body.get("manual_observations", [])
    if not isinstance(manual, list) or len(manual) > MAX_MANUAL:
        raise HTTPException(422, "manual_observations must be a short list")
    cleaned = []
    seen = set()
    for item in manual:
        if not isinstance(item, dict):
            raise HTTPException(422, "manual observations must be objects")
        identifier, t_ms, text = item.get("id"), item.get("t_ms"), item.get("text")
        if not isinstance(identifier, str) or not 1 <= len(identifier) <= 64 or identifier in seen:
            raise HTTPException(422, "manual observation ids must be short and unique")
        if isinstance(t_ms, bool) or not isinstance(t_ms, int | float) or not isfinite(t_ms):
            raise HTTPException(422, "manual observation t_ms must be a finite number")
        end_ms = max(
            document["elapsed_ms"],
            max((point["t_ms"] for point in document["trace"]), default=0),
        )
        if not 0 <= t_ms <= end_ms:
            raise HTTPException(422, "Manual observation time must be within this attempt")
        if not isinstance(text, str) or not text.strip() or len(text) > 2000:
            raise HTTPException(422, "manual observation text must be a nonempty string")
        seen.add(identifier)
        cleaned.append({"id": identifier, "t_ms": int(t_ms), "text": text})
    return {"notes": notes, "decisions": dict(decisions), "manual_observations": cleaned}


def build_router(store, media_root, origins):
    router = APIRouter()

    def require_finished(session_id):
        if session_id in store.active_sessions:
            raise HTTPException(409, "Stop the active assessment before changing its record")

    def load_or_404(session_id):
        document = store.get(_session_id(session_id))
        if document is None:
            raise HTTPException(404, "Unknown session")
        return document

    @router.get("/api/protocols")
    def protocols():
        return [protocol.to_dict() for protocol in list_protocols()]

    @router.get("/api/sessions")
    def sessions():
        return store.list()

    @router.get("/api/sessions/{session_id}")
    def session(session_id: str):
        return load_or_404(session_id)

    @router.get("/api/sessions/{session_id}/export")
    def export(session_id: str):
        document = load_or_404(session_id)
        document["export"] = {
            "exported_at": now_iso(),
            "includes": ["derived measurements", "events", "review"],
            "excludes": ["images", "frames"],
        }
        filename = f"secondhands-{document['protocol_id']}-{session_id}.json"
        return JSONResponse(
            json.loads(json.dumps(document, allow_nan=False)),
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @router.delete("/api/sessions/{session_id}")
    def delete(session_id: str, request: Request):
        _require_origin(request, origins)
        _session_id(session_id)
        require_finished(session_id)
        removed = store.delete(session_id)
        media.delete(media_root, session_id)
        if not removed:
            raise HTTPException(404, "Unknown session")
        return {"ok": True}

    @router.post("/api/sessions/{session_id}/baseline")
    def baseline(session_id: str, request: Request):
        _require_origin(request, origins)
        require_finished(session_id)
        try:
            if not store.mark_baseline(_session_id(session_id)):
                raise HTTPException(404, "Unknown session")
        except ValueError as failure:
            raise HTTPException(422, str(failure)) from None
        return {"ok": True}

    @router.put("/api/sessions/{session_id}/review")
    async def review(session_id: str, request: Request):
        _require_origin(request, origins)
        require_finished(session_id)
        document = load_or_404(session_id)
        try:
            body = await request.json()
        except ValueError:
            raise HTTPException(422, "Review body must be JSON") from None
        cleaned = _check_review(body, document)
        if document["review_status"] == "reviewed":
            document["review_history"].append(
                {
                    "replaced_at": now_iso(),
                    "reviewed_at": document.get("reviewed_at"),
                    "review": document["review"],
                }
            )
        document["review"] = cleaned
        document["review_status"] = "reviewed"
        document["reviewed_at"] = now_iso()
        store.save(document)
        return store.get(session_id)

    @router.get("/api/sessions/{session_id}/references/{position}.jpg")
    def reference_image(session_id: str, position: str):
        path = media.reference_path(media_root, _session_id(session_id), position)
        if path is None:
            raise HTTPException(404, "No reference image")
        return FileResponse(path, media_type="image/jpeg")

    @router.get("/api/sessions/{session_id}/frames")
    def frames(session_id: str):
        entries = media.time_map(media_root, _session_id(session_id))
        if entries is None:
            raise HTTPException(404, "No recording")
        return [{"frame_id": e["frame_id"], "t_ms": e["t_ms"]} for e in entries]

    @router.get("/api/sessions/{session_id}/frame")
    def frame(session_id: str, t_ms: int = 0):
        found = media.frame_at(media_root, _session_id(session_id), t_ms)
        if found is None:
            raise HTTPException(404, "No frame at or before that time")
        path, entry = found
        return FileResponse(
            path,
            media_type="image/jpeg",
            headers={"X-Frame-T-Ms": str(entry["t_ms"]), "X-Frame-Id": str(entry["frame_id"])},
        )

    return router
