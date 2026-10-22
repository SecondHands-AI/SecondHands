"""Live metrics and a structured event log for the tracker service.

The data-collection days need two things the session records alone do not give: a view
of how the service is behaving right now (is a session running, how fast are frames
arriving, how long does the NPU take, what failed), and a searchable log of everything
that happened. Both are kept in memory, bounded, and safe to call from any thread.

- `Metrics` holds counters (sessions started, completed, rejected, errors), the current
  session's live numbers, and recent inference and frame-interval samples, and returns a
  `snapshot()` for `GET /api/metrics`.
- `EventLog` keeps the last few thousand structured events (time, level, kind, message,
  session, details) for `GET /api/logs`, and appends each one as a JSON line to
  `logs/events-YYYY-MM-DD.jsonl` beside the database so nothing is lost on restart.
  A `logging.Handler` feeds warnings and errors from the rest of the service (uvicorn,
  FastAPI, our modules) into the same log.

Nothing here stores frames, keypoints or names: events carry role labels, protocol ids,
session ids and numbers only.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections import Counter, deque
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from statistics import median
from typing import Any

LEVELS = ("debug", "info", "warning", "error")
LIVE_WINDOW_S = 5.0


def _now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def _percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(q * (len(ordered) - 1))))
    return round(ordered[index], 2)


class EventLog:
    """Bounded in-memory event log, mirrored to a daily JSONL file."""

    def __init__(self, directory: Path | None = None, capacity: int = 5000):
        self.directory = directory
        self._events: deque[dict[str, Any]] = deque(maxlen=capacity)
        self._lock = threading.Lock()
        self._next_id = 1

    def add(
        self,
        level: str,
        kind: str,
        message: str,
        *,
        session_id: str | None = None,
        **details: Any,
    ) -> dict[str, Any]:
        level = level if level in LEVELS else "info"
        with self._lock:
            event = {
                "id": self._next_id,
                "time": _now_iso(),
                "level": level,
                "kind": kind,
                "message": message,
                "session_id": session_id,
                "details": {k: v for k, v in details.items() if v is not None},
            }
            self._next_id += 1
            self._events.append(event)
        self._persist(event)
        return event

    def restore(self) -> int:
        """Reload the newest persisted events from the JSONL files; returns how many.

        The browser build calls this when its page reloads, so the Logs page keeps the
        sessions run earlier on the same device. The laptop service starts empty instead.
        """
        if self.directory is None or not self.directory.is_dir():
            return 0
        lines: list[str] = []
        for path in sorted(self.directory.glob("events-*.jsonl")):
            with suppress(OSError):
                lines.extend(path.read_text(encoding="utf-8").splitlines())
        restored = []
        for line in lines[-(self._events.maxlen or len(lines)) :]:
            with suppress(ValueError):
                restored.append(json.loads(line))
        with self._lock:
            for event in restored:
                event["id"] = self._next_id
                self._next_id += 1
                self._events.append(event)
        return len(restored)

    def _persist(self, event: dict[str, Any]) -> None:
        if self.directory is None:
            return
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            path = self.directory / f"events-{event['time'][:10]}.jsonl"
            with path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(event, default=str) + "\n")
        except Exception:  # A full disk must never stop a test.
            pass

    def query(
        self,
        *,
        level: str | None = None,
        kind: str | None = None,
        session_id: str | None = None,
        text: str | None = None,
        after_id: int = 0,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        """Newest first. `level` is a minimum level; `text` matches message or details."""
        minimum = LEVELS.index(level) if level in LEVELS else 0
        needle = text.lower() if text else None
        with self._lock:
            events = list(self._events)
        out = []
        for event in reversed(events):
            if event["id"] <= after_id:
                break
            if LEVELS.index(event["level"]) < minimum:
                continue
            if kind and event["kind"] != kind:
                continue
            if session_id and event["session_id"] != session_id:
                continue
            if needle and needle not in (event["message"] + json.dumps(event["details"])).lower():
                continue
            out.append(event)
            if len(out) >= limit:
                break
        return out

    def kinds(self) -> dict[str, int]:
        with self._lock:
            return dict(Counter(event["kind"] for event in self._events))


class LogHandler(logging.Handler):
    """Feeds Python logging records (warning and above by default) into the event log."""

    def __init__(self, log: EventLog, level: int = logging.WARNING):
        super().__init__(level)
        self.log = log

    def emit(self, record: logging.LogRecord) -> None:
        try:
            level = "error" if record.levelno >= logging.ERROR else "warning"
            if record.levelno < logging.WARNING:
                level = "info"
            self.log.add(level, "server", record.getMessage(), logger=record.name)
        except Exception:
            pass


class Metrics:
    """Counters, the live session's numbers and recent latency samples."""

    def __init__(self, sample_size: int = 3000):
        self.started = time.monotonic()
        self.started_at = _now_iso()
        self.counters: Counter[str] = Counter()
        self._lock = threading.Lock()
        self._inference: deque[float] = deque(maxlen=sample_size)
        self._intervals: deque[float] = deque(maxlen=sample_size)
        self._live: dict[str, Any] | None = None
        self._frame_times: deque[float] = deque()
        self.last_session: dict[str, Any] | None = None

    # Session lifecycle -------------------------------------------------------------

    def session_started(self, session_id: str, protocol: str, participant: str, **flags) -> None:
        with self._lock:
            self.counters["sessions_started"] += 1
            self._live = {
                "session_id": session_id,
                "protocol": protocol,
                "participant_label": participant,
                "started": time.monotonic(),
                "started_at": _now_iso(),
                "frames": 0,
                "frames_with_person": 0,
                "last_captured_ms": None,
                **flags,
            }
            self._frame_times.clear()

    def frame(self, captured_ms: float, inference_ms: float | None, has_person: bool) -> None:
        now = time.monotonic()
        with self._lock:
            live = self._live
            if live is None:
                return
            live["frames"] += 1
            live["frames_with_person"] += int(has_person)
            if live["last_captured_ms"] is not None:
                gap = captured_ms - live["last_captured_ms"]
                if gap > 0:
                    self._intervals.append(gap)
            live["last_captured_ms"] = captured_ms
            if inference_ms is not None:
                self._inference.append(float(inference_ms))
            self._frame_times.append(now)
            while self._frame_times and now - self._frame_times[0] > LIVE_WINDOW_S:
                self._frame_times.popleft()
            self.counters["frames"] += 1

    def session_ended(self, summary: dict[str, Any] | None, *, stored: bool) -> None:
        with self._lock:
            live = self._live
            self._live = None
            self._frame_times.clear()
            if live is None:
                return
            self.counters["sessions_stored" if stored else "sessions_discarded"] += 1
            if summary:
                quality = summary.get("quality") or "unknown"
                self.counters[f"quality_{quality}"] += 1
            self.last_session = {
                "session_id": live["session_id"],
                "protocol": live["protocol"],
                "participant_label": live["participant_label"],
                "started_at": live["started_at"],
                "seconds": round(time.monotonic() - live["started"], 1),
                "frames": live["frames"],
                "reps": (summary or {}).get("reps"),
                "quality": (summary or {}).get("quality"),
            }

    def count(self, name: str, amount: int = 1) -> None:
        with self._lock:
            self.counters[name] += amount

    # Snapshot ---------------------------------------------------------------------

    def snapshot(self, busy: bool) -> dict[str, Any]:
        with self._lock:
            inference = list(self._inference)
            intervals = list(self._intervals)
            live = dict(self._live) if self._live else None
            frames_window = len(self._frame_times)
            counters = dict(self.counters)
            last = dict(self.last_session) if self.last_session else None
        if live:
            elapsed = time.monotonic() - live.pop("started")
            live["elapsed_s"] = round(elapsed, 1)
            live["fps"] = round(frames_window / min(LIVE_WINDOW_S, max(elapsed, 0.001)), 1)
            live["person_visible"] = (
                round(live["frames_with_person"] / live["frames"], 3) if live["frames"] else None
            )
        recent = inference[-300:]
        return {
            "time": _now_iso(),
            "uptime_s": round(time.monotonic() - self.started, 1),
            "started_at": self.started_at,
            "busy": busy,
            "live": live,
            "last_session": last,
            "counters": counters,
            "inference_ms": {
                "samples": len(inference),
                "p50": _percentile(inference, 0.5),
                "p95": _percentile(inference, 0.95),
                "p99": _percentile(inference, 0.99),
                "recent": [round(v, 2) for v in recent[-120:]],
            },
            "frame_interval_ms": {
                "samples": len(intervals),
                "p50": _percentile(intervals, 0.5),
                "p95": _percentile(intervals, 0.95),
                "fps_median": round(1000 / median(intervals), 1) if intervals else None,
            },
            "resources": _resources(),
        }


def _resources() -> dict[str, Any] | None:
    try:
        import psutil
    except ImportError:
        return None
    try:
        process = psutil.Process()
        disk = psutil.disk_usage(str(Path.cwd()))
        return {
            "cpu_percent": psutil.cpu_percent(interval=None),
            "memory_percent": psutil.virtual_memory().percent,
            "process_rss_mb": round(process.memory_info().rss / 1_048_576, 1),
            "disk_free_gb": round(disk.free / 1_073_741_824, 1),
        }
    except Exception:
        return None


class HardwareFeed:
    """Listens to the team's hardware stats server and keeps the last two minutes.

    The stats server (`scripts/stats-server`, run separately on the laptop) streams one
    JSON line a second over a WebSocket: `{"t", "cpu", "mem", "gpu", "npu"}` in percent.
    Set `SECONDHANDS_HWSTATS_URL` (for example `ws://127.0.0.1:8790/stats`) to enable it;
    the feed reconnects quietly when the server is not running.
    """

    def __init__(self, url: str | None, keep: int = 120):
        self.url = url
        self._samples: deque[dict[str, Any]] = deque(maxlen=keep)
        self._task = None
        self.connected = False

    def ensure_started(self) -> None:
        if not self.url or self._task is not None:
            return
        import asyncio

        try:
            self._task = asyncio.get_running_loop().create_task(self._run())
        except RuntimeError:
            self._task = None

    async def _run(self) -> None:
        import asyncio

        import websockets

        while True:
            try:
                async with websockets.connect(self.url, open_timeout=3) as ws:
                    self.connected = True
                    async for message in ws:
                        try:
                            sample = json.loads(message)
                        except ValueError:
                            continue
                        self._samples.append(
                            {k: sample.get(k) for k in ("t", "cpu", "mem", "gpu", "npu")}
                        )
            except asyncio.CancelledError:
                raise
            except Exception:
                pass
            self.connected = False
            await asyncio.sleep(10)

    def snapshot(self) -> dict[str, Any] | None:
        if not self.url:
            return None
        samples = list(self._samples)
        latest = samples[-1] if samples else None
        return {
            "connected": self.connected,
            "latest": latest,
            "npu_recent": [s.get("npu") for s in samples],
            "gpu_recent": [s.get("gpu") for s in samples],
            "npu_peak": max((s.get("npu") or 0 for s in samples), default=None),
        }
