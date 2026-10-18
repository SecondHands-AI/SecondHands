"""Consented local evidence: reference JPEGs and a JPEG frame sequence with a capture-time map.

Nothing here is written unless the attempt was opened with recording consent. Frame times come
from the capture clock, never from inference completion. The frame sequence is the recording
format because a browser-playable video codec is not guaranteed in the OpenCV build on the
laptop; the time map keeps every frame seekable from a measurement.
"""

import json
import re
import shutil
from bisect import bisect_right
from pathlib import Path

SESSION_ID = re.compile(r"^[a-f0-9]{32}$")


def session_dir(media_root, session_id):
    if not SESSION_ID.fullmatch(session_id):
        raise ValueError("Malformed session id")
    root = Path(media_root).resolve()
    directory = (root / session_id).resolve()
    if not directory.is_relative_to(root) or directory == root:
        raise ValueError("Evidence directory is outside the managed media directory")
    return directory


class Recorder:
    """Writes one attempt's evidence. All methods run on the worker thread."""

    def __init__(self, media_root, session_id):
        self.root = session_dir(media_root, session_id)
        self.frames_dir = self.root / "frames"
        self.time_map = []
        self.started = False

    def save_reference(self, position, jpeg):
        if position not in ("seated", "standing") or not jpeg:
            return None
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / f"{position}.jpg").write_bytes(jpeg)
        return f"{position}.jpg"

    def write_frame(self, frame_id, t_ms, jpeg):
        if not jpeg:
            return
        self.frames_dir.mkdir(parents=True, exist_ok=True)
        index = len(self.time_map)
        (self.frames_dir / f"{index:06d}.jpg").write_bytes(jpeg)
        self.time_map.append({"index": index, "frame_id": int(frame_id), "t_ms": int(t_ms)})
        self.started = True

    def finish(self):
        """Write the time map and return the recording descriptor (without URLs), or None."""
        if not self.time_map:
            return None
        (self.root / "frames.json").write_text(
            json.dumps(self.time_map, allow_nan=False), encoding="utf-8"
        )
        return {
            "format": "frames",
            "frame_count": len(self.time_map),
            "duration_ms": self.time_map[-1]["t_ms"] - self.time_map[0]["t_ms"],
            "first_t_ms": self.time_map[0]["t_ms"],
        }


def reference_path(media_root, session_id, position):
    if position not in ("seated", "standing"):
        return None
    path = session_dir(media_root, session_id) / f"{position}.jpg"
    return path if path.is_file() else None


def time_map(media_root, session_id):
    path = session_dir(media_root, session_id) / "frames.json"
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def frame_at(media_root, session_id, t_ms):
    """Path of the last recorded frame whose t_ms <= the requested time, or None."""
    entries = time_map(media_root, session_id)
    if not entries:
        return None
    times = [entry["t_ms"] for entry in entries]
    position = bisect_right(times, t_ms) - 1
    if position < 0:
        return None
    entry = entries[position]
    path = session_dir(media_root, session_id) / "frames" / f"{entry['index']:06d}.jpg"
    return (path, entry) if path.is_file() else None


def delete(media_root, session_id):
    directory = session_dir(media_root, session_id)
    if directory.is_dir():
        shutil.rmtree(directory)
        return True
    return False
