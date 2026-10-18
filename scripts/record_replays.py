"""Record tracker sessions for the static (GitHub Pages) build of the app.

Each protocol's movement trace (synthetic keypoints, never video) is played through the
real tracker service in-process, and every message the service sends is saved with the
trace time it belongs to. The Pages build of the UI replays these files instead of
opening a WebSocket, so the real Home and Clinic views run without the Python service.

Usage (from the repository root, with the dev environment):
    python scripts/record_replays.py --traces <folder of <protocol>.jsonl> --out docs/app/replays

Protocols without a trace file in --traces get a synthetic chair-stand trace (5xsts,
cs-30). 5xsts is also recorded as a hands-free session that starts with a raised hand.
"""

import argparse
import json
import sys
import threading
from dataclasses import replace
from pathlib import Path
from time import sleep

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fastapi.testclient import TestClient  # noqa: E402

from secondhands.api.app import create_app  # noqa: E402
from secondhands.api.tracker import CLINICAL_PROTOCOLS  # noqa: E402
from secondhands.perception.base import COCO_JOINTS, Keypoints  # noqa: E402

FPS = 30
IMAGE = (640, 480)
ORIGIN = {"origin": "http://127.0.0.1:5173"}


def frontal_pose(drop: float) -> Keypoints:
    """A seated-to-standing frontal pose; `drop` is knee drop below hips in torso lengths."""
    joints = {name: (0.5, 0.2, 0.9) for name in COCO_JOINTS}
    joints["left_shoulder"], joints["right_shoulder"] = (0.45, 0.3, 0.9), (0.55, 0.3, 0.9)
    joints["left_hip"], joints["right_hip"] = (0.46, 0.5, 0.9), (0.54, 0.5, 0.9)
    knee_y = 0.5 + drop * 0.2
    joints["left_knee"], joints["right_knee"] = (0.45, knee_y, 0.9), (0.55, knee_y, 0.9)
    joints["left_ankle"] = (0.45, min(knee_y + 0.2, 1.0), 0.9)
    joints["right_ankle"] = (0.55, min(knee_y + 0.2, 1.0), 0.9)
    joints["left_wrist"], joints["right_wrist"] = (0.52, 0.36, 0.9), (0.48, 0.36, 0.9)
    return Keypoints(
        tuple(joints[n] for n in COCO_JOINTS), IMAGE, 1.6, "replay", "synthetic trace", 0.95
    )


def ramp(a: float, b: float, seconds: float) -> list[float]:
    n = max(round(seconds * FPS), 1)
    return [a + (b - a) * (i + 1) / n for i in range(n)]


def sts(reps: int, rise=0.9, hold=0.4, sit=0.9, rest=0.4, seated=0.3, standing=1.1) -> list:
    values = [seated] * round(1.0 * FPS)
    for _ in range(reps):
        values += ramp(seated, standing, rise) + [standing] * round(hold * FPS)
        values += ramp(standing, seated, sit) + [seated] * round(rest * FPS)
    values += [seated] * round(1.5 * FPS)
    return [frontal_pose(v) for v in values]


def raised_hand(base: Keypoints) -> Keypoints:
    joints = list(base.joints)
    joints[9] = (0.4, 0.05, 0.9)
    return replace(base, joints=tuple(joints))


def load_trace(path: Path) -> list:
    frames = []
    for line in path.read_text().splitlines():
        if line.strip():
            record = json.loads(line)
            frames.append(Keypoints.from_dict(record) if record.get("keypoints") else None)
    return frames


class TraceBackend:
    """Hands the tracker one recorded frame per call on a 30 fps clock, then holds."""

    runtime = "replay of synthetic movement"
    model = "real analysis engine"

    def __init__(self, frames, preview=False):
        self.frames, self.index, self.done = frames, 0, threading.Event()

    def open(self, index):
        return 0.0

    def frame(self):
        if self.index >= len(self.frames):
            self.done.set()
            sleep(0.002)
        pose = self.frames[min(self.index, len(self.frames) - 1)]
        captured_ms = round(self.index * 1000 / FPS)
        self.index += 1
        return pose, captured_ms, IMAGE, None

    def close(self):
        pass


def record(frames, protocol: str, hands_free: bool, tmp: Path) -> list:
    backends = []

    def factory(preview=False):
        backend = TraceBackend(frames, preview)
        backends.append(backend)
        return backend

    app = create_app(
        tracker_backend_factory=factory, db_path=tmp / "replay.sqlite", resources=False
    )
    messages, last_ms = [], 0.0
    with TestClient(app) as client, client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
        ws.send_json(
            {
                "type": "start",
                "protocol": protocol,
                "participant_label": "P-A",
                "camera_index": 0,
                "hands_free": hands_free,
            }
        )
        while True:
            message = ws.receive_json()
            if message.get("type") == "pose":
                last_ms = message["captured_ms"]
            messages.append([round(last_ms), message])
            if backends and backends[0].done.is_set():
                break
        ws.send_json({"type": "stop"})
        while True:
            message = ws.receive_json()
            if message.get("type") == "stopped":
                break
            messages.append([round(last_ms) + 400, message])
    return messages


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--traces", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=ROOT / "docs" / "app" / "replays")
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    tmp = args.out / ".tmp"
    tmp.mkdir(exist_ok=True)
    built = {"5xsts": sts(5), "cs-30": sts(13, rest=0.6)}
    for protocol in CLINICAL_PROTOCOLS:
        path = args.traces / f"{protocol}.jsonl"
        frames = load_trace(path) if path.exists() else built.get(protocol)
        if frames is None:
            print(f"skip {protocol}: no trace", file=sys.stderr)
            continue
        session = record(frames, protocol, False, tmp)
        (args.out / f"{protocol}.json").write_text(json.dumps(session, separators=(",", ":")))
        print(f"{protocol}: {len(session)} messages", file=sys.stderr)
    seated = built["5xsts"][0]
    lead = [seated] * FPS + [raised_hand(seated)] * round(1.2 * FPS) + [seated] * round(3.5 * FPS)
    session = record(lead + built["5xsts"], "5xsts", True, tmp)
    (args.out / "5xsts.hands-free.json").write_text(json.dumps(session, separators=(",", ":")))
    print(f"5xsts hands-free: {len(session)} messages", file=sys.stderr)
    with TestClient(create_app(db_path=tmp / "replay.sqlite", resources=False)) as client:
        (args.out / "protocols.json").write_text(json.dumps(client.get("/api/protocols").json()))
    for leftover in tmp.iterdir():
        leftover.unlink()
    tmp.rmdir()


if __name__ == "__main__":
    main()
