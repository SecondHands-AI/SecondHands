"""Tracker WebSocket, sessions API, and storage, driven by a fake pose backend.

The fake backend replays a synthetic 5xSTS trace (five clean sit-to-stand cycles at
30 frames per second) through the real analysis engine, so the socket must emit five
`stand` events and a `session_summary` with five reps, without any model or camera.
The walking tests replay the synthetic traces from `walk_traces.py` the same way.
"""

import json
import threading
from time import sleep

import pytest
from walk_traces import gait_trace, tug_trace

pytest.importorskip("fastapi", reason="Install the dashboard extra for API tests")
from fastapi.testclient import TestClient

from secondhands.api.__main__ import api_port
from secondhands.api.app import create_app
from secondhands.perception.base import COCO_JOINTS, Keypoints
from secondhands.storage.db import SessionStore, resolve_db_path

ORIGIN = {"origin": "http://localhost:5173"}
IMAGE = (640, 480)
FPS = 30
FRAME_MS = 1000 / FPS


def frontal_pose(drop: float, confidence: float = 0.9) -> Keypoints:
    """A person facing the camera: torso length 0.2, knees `drop` torso lengths below hips."""
    joints = {name: (0.5, 0.2, confidence) for name in COCO_JOINTS}
    joints["left_shoulder"] = (0.45, 0.3, confidence)
    joints["right_shoulder"] = (0.55, 0.3, confidence)
    joints["left_hip"] = (0.46, 0.5, confidence)
    joints["right_hip"] = (0.54, 0.5, confidence)
    knee_y = 0.5 + drop * 0.2
    joints["left_knee"] = (0.45, knee_y, confidence)
    joints["right_knee"] = (0.55, knee_y, confidence)
    joints["left_ankle"] = (0.45, min(knee_y + 0.2, 1.0), confidence)
    joints["right_ankle"] = (0.55, min(knee_y + 0.2, 1.0), confidence)
    return Keypoints(
        tuple(joints[name] for name in COCO_JOINTS), IMAGE, 7.5, "fake", "synthetic-pose", 0.95
    )


def ramp(start: float, end: float, seconds: float):
    frames = max(int(round(seconds * FPS)), 1)
    return [start + (end - start) * (i + 1) / frames for i in range(frames)]


def sts_signal(reps=5, seated=0.3, standing=1.1, rise_s=1.0, hold_s=0.5, sit_s=1.0, rest_s=0.5):
    values = [seated] * int(rest_s * FPS)
    for _ in range(reps):
        values += ramp(seated, standing, rise_s)
        values += [standing] * int(hold_s * FPS)
        values += ramp(standing, seated, sit_s)
        values += [seated] * int(rest_s * FPS)
    return values


class FakePoseBackend:
    """Replays the synthetic trace, then holds the final seated pose slowly forever."""

    runtime = "fake"
    model = "synthetic-pose"
    instances: list["FakePoseBackend"] = []

    def __init__(self, preview=False, trace=None, fail_open=False):
        self.preview = preview
        self.trace = list(trace if trace is not None else sts_signal())
        self.fail_open = fail_open
        self.index = 0
        self.closed = threading.Event()
        self.frames = 0
        FakePoseBackend.instances.append(self)

    def open(self, index):
        if self.fail_open:
            raise FileNotFoundError("no model")
        return 3.0

    def frame(self):
        if self.index < len(self.trace):
            drop = self.trace[self.index]
        else:
            drop = self.trace[-1]
            sleep(0.01)
        captured_ms = round(self.index * FRAME_MS)
        self.index += 1
        self.frames += 1
        if drop is None or isinstance(drop, Keypoints):
            pose = drop  # a walking trace supplies whole frames
        else:
            pose = frontal_pose(drop)
        preview = "ZmFrZQ==" if self.preview and self.index % 6 == 1 else None
        return pose, captured_ms, IMAGE, preview

    def close(self):
        self.closed.set()


@pytest.fixture
def client(tmp_path):
    FakePoseBackend.instances = []
    app = create_app(
        tracker_backend_factory=FakePoseBackend, db_path=tmp_path / "db.sqlite", resources=False
    )
    with TestClient(app) as client:
        yield client


def start(ws, **overrides):
    ws.send_json(
        {
            "type": "start",
            "protocol": "5xsts",
            "participant_label": "P-A",
            "camera_index": 0,
            **overrides,
        }
    )
    return ws.receive_json()


def wait_until_free(client, seconds=2.0):
    """Cleanup after a disconnect runs on the server loop; poll the status endpoint."""
    for _ in range(int(seconds / 0.02)):
        if client.get("/api/tracker/status").json() == {"busy": False}:
            return True
        sleep(0.02)
    return False


def collect_until(ws, predicate, limit=5000):
    """Receive messages until one satisfies `predicate`; return all of them."""
    received = []
    for _ in range(limit):
        message = ws.receive_json()
        received.append(message)
        if predicate(message):
            return received
    raise AssertionError("Condition not met within the message limit")


def test_fake_backend_replay_emits_five_stands_then_a_summary(client):
    with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
        hello = start(ws)
        assert hello["type"] == "started"
        assert hello["protocol"] == "5xsts" and hello["participant_label"] == "P-A"
        assert hello["runtime"] == "fake" and hello["model"] == "synthetic-pose"
        assert hello["thresholds"]["seated_drop"] == 0.5
        messages = collect_until(ws, lambda m: m["type"] == "stand" and m["rep"] == 5)
        types = [m["type"] for m in messages]
        assert types.count("stand") == 5
        assert types.count("rep_event") == 4  # the fifth sit has not been confirmed yet
        pose = next(m for m in messages if m["type"] == "pose" and m["keypoints"])
        assert len(pose["keypoints"]) == 17 and len(pose["keypoints"][0]) == 3
        assert set(pose["angles"]) == {"left_knee", "right_knee", "trunk_lean", "leg_drop"}
        assert pose["runtime"] == "fake" and pose["inference_ms"] == 7.5
        assert pose["frame_id"] >= 1 and pose["phase"] in ("idle", "seated", "rising")
        rep = next(m for m in messages if m["type"] == "rep_event")
        for field in (
            "session_id",
            "exercise",
            "rep",
            "phase",
            "duration_ms",
            "depth_score",
            "cues",
            "source",
        ):
            assert field in rep
        assert rep["source"] == "rules" and rep["rise_ms"] > 0 and rep["sit_ms"] > 0
        assert types.index("rep_event") < len(types)
        # Pose messages are throttled to about 15 Hz against a 30 fps trace.
        last_pose = max(m["frame_id"] for m in messages if m["type"] == "pose")
        poses = sum(1 for m in messages if m["type"] == "pose")
        assert poses <= last_pose / 2 + 2
        captured = [m["captured_ms"] for m in messages if m["type"] == "pose"]
        assert all(b - a >= 66 for a, b in zip(captured, captured[1:], strict=False))
        ws.send_json({"type": "stop"})
        tail = collect_until(ws, lambda m: m["type"] == "stopped")
        summary = next(m for m in tail if m["type"] == "session_summary")
        assert summary["reps"] == 5 and summary["protocol"] == "5xsts"
        assert summary["score"]["complete"] and summary["score"]["total_s"] > 0
        assert summary["stored"] is True and summary["runtime"] == "fake"
        assert summary["median_inference_ms"] == 7.5
        session_id = summary["session_id"]
        assert tail[-1]["session_id"] == session_id
    backend = FakePoseBackend.instances[0]
    assert backend.closed.wait(1)

    listed = client.get("/api/sessions").json()
    assert [row["id"] for row in listed] == [session_id]
    assert listed[0]["participant_label"] == "P-A" and listed[0]["reps"] == 5
    detail = client.get(f"/api/sessions/{session_id}").json()
    assert detail["summary"]["reps"] == 5
    assert sum(1 for e in detail["events"] if e["type"] == "stand") == 5
    assert detail["thresholds"]["standing_drop"] == 0.75
    export = client.get(f"/api/sessions/{session_id}/export")
    assert export.status_code == 200
    assert export.headers["content-disposition"].endswith(f'"{session_id}.json"')
    record = export.json()
    assert record["participant_label"] == "P-A" and record["protocol"] == "5xsts"
    assert record["reps"] == 5 and record["total_time_ms"] > 0
    assert len(record["transitions"]) == 5
    assert record["transitions"][0]["sit_to_stand_ms"] > 0
    assert record["transitions"][0]["stand_to_sit_ms"] > 0
    assert record["transitions"][4]["stand_to_sit_ms"] is None
    assert record["quality"] in ("pass", "review", "invalid")
    assert record["model"] == "synthetic-pose" and record["runtime"] == "fake"
    assert record["median_inference_ms"] == 7.5 and record["contains_video"] is False
    assert client.get("/api/sessions/missing").status_code == 404
    assert client.get("/api/sessions/missing/export").status_code == 404


def test_threshold_change_invalidates_the_running_attempt(client):
    with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
        start(ws)
        collect_until(ws, lambda m: m["type"] == "stand" and m["rep"] == 2)
        ws.send_json({"type": "set_thresholds", "thresholds": {"rise_s": 1.5, "seated_drop": 0.45}})
        messages = collect_until(ws, lambda m: m["type"] == "thresholds")
        ack = messages[-1]
        assert ack["attempt_reset"] is True and ack["version"] == 2
        assert ack["thresholds"]["rise_s"] == 1.5 and ack["thresholds"]["seated_drop"] == 0.45
        after = collect_until(ws, lambda m: m["type"] == "stand")
        assert all(m["version"] == 2 for m in after if m["type"] != "thresholds")
        assert after[-1]["rep"] == 1
        ws.send_json({"type": "set_thresholds", "thresholds": {"nope": 1}})
        assert collect_until(ws, lambda m: m["type"] == "error")[-1]["fatal"] is False
        ws.send_json({"type": "stop"})
        tail = collect_until(ws, lambda m: m["type"] == "stopped")
        summary = next(m for m in tail if m["type"] == "session_summary")
        assert summary["reps"] < 5 and summary["thresholds"]["rise_s"] == 1.5


def test_second_session_gets_409_while_the_camera_is_owned(client):
    with client.websocket_connect("/api/tracker", headers=ORIGIN) as first:
        start(first)
        assert client.get("/api/tracker/status").json() == {"busy": True}
        with client.websocket_connect("/api/tracker", headers=ORIGIN) as second:
            refused = start(second)
            assert refused["type"] == "error" and refused["status"] == 409
        with client.websocket_connect("/api/session", headers=ORIGIN) as dashboard:
            dashboard.send_json({"type": "start", "camera_index": 0})
            assert dashboard.receive_json()["type"] == "error"
    assert wait_until_free(client)


def test_disconnect_stores_the_session_and_releases_the_camera(client):
    with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
        start(ws)
        collect_until(ws, lambda m: m["type"] == "stand")
    assert FakePoseBackend.instances[0].closed.wait(1)
    assert wait_until_free(client)
    sessions = client.get("/api/sessions").json()
    assert len(sessions) == 1 and sessions[0]["reps"] >= 1
    with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
        assert start(ws)["type"] == "started"


def test_failed_backend_open_is_reported_and_frees_the_camera(tmp_path):
    app = create_app(
        tracker_backend_factory=lambda preview=False: FakePoseBackend(preview, fail_open=True),
        db_path=tmp_path / "db.sqlite",
        resources=False,
    )
    with TestClient(app) as client:
        with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
            refused = start(ws)
            assert refused["type"] == "error" and refused["status"] == 503
            assert "SECONDHANDS_POSE_MODEL" in refused["message"]
            assert client.get("/api/tracker/status").json() == {"busy": False}


def test_start_rejects_bad_labels_and_protocols(client):
    with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
        assert start(ws, participant_label="x" * 40)["type"] == "error"
        assert start(ws, protocol="tango")["type"] == "error"
        assert start(ws, thresholds={"seated_drop": "wide"})["type"] == "error"
        assert client.get("/api/tracker/status").json() == {"busy": False}
    protocols = {p["id"]: p for p in client.get("/api/protocols").json()}
    assert (
        protocols["5xsts"]["target_reps"] == 5 and "seated_drop" in protocols["5xsts"]["thresholds"]
    )
    assert "down_deg" in protocols["squat"]["thresholds"]
    assert protocols["5xsts"]["course"] is None
    assert protocols["gait-4m"]["course"]["metres"] == 4.0
    assert protocols["tug"]["course"]["metres"] == 3.0


def test_origin_is_required(client):
    from starlette.websockets import WebSocketDisconnect

    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/api/tracker", headers={"origin": "https://other.test"}):
            pass


def test_baseline_and_note_round_trip(client):
    with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
        start(ws)
        collect_until(ws, lambda m: m["type"] == "stand" and m["rep"] == 5)
        ws.send_json({"type": "stop"})
        tail = collect_until(ws, lambda m: m["type"] == "stopped")
        first = next(m for m in tail if m["type"] == "session_summary")
        assert "baseline" not in first
        ws.send_json({"type": "mark_baseline"})
        marked = collect_until(ws, lambda m: m["type"] == "baseline")[-1]
        assert marked["session_id"] == first["session_id"] and marked["reps"] == 5
        ws.send_json({"type": "note", "text": "Chair with arms; hands on lap."})
        assert (
            collect_until(ws, lambda m: m["type"] == "noted")[-1]["session_id"]
            == first["session_id"]
        )
        # The next session for the same participant and protocol compares with the baseline.
        hello = start(ws)
        assert hello["baseline"]["session_id"] == first["session_id"]
        collect_until(ws, lambda m: m["type"] == "stand" and m["rep"] == 5)
        ws.send_json({"type": "stop"})
        tail = collect_until(ws, lambda m: m["type"] == "stopped")
        second = next(m for m in tail if m["type"] == "session_summary")
        assert second["baseline"]["reps"] == 5 and second["baseline_delta"]["reps"] == 0
    sessions = client.get("/api/sessions").json()
    assert [s["is_baseline"] for s in sessions] == [False, True]
    assert sessions[1]["note"] == "Chair with arms; hands on lap."
    export = client.get(f"/api/sessions/{second['session_id']}/export").json()
    assert export["baseline"]["session_id"] == first["session_id"]
    assert client.post(f"/api/sessions/{first['session_id']}/note", json={"note": "x"}).json() == {
        "ok": True
    }
    assert client.post("/api/sessions/nope/baseline").status_code == 404


def walking_client(tmp_path, trace):
    app = create_app(
        tracker_backend_factory=lambda preview=False: FakePoseBackend(preview, trace=trace),
        db_path=tmp_path / "db.sqlite",
        resources=False,
    )
    return TestClient(app)


def test_gait_4m_start_with_a_course_times_two_trials(tmp_path):
    with walking_client(tmp_path, gait_trace()) as client:
        with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
            hello = start(ws, protocol="gait-4m", course={"start": 0.2, "finish": 0.8, "metres": 4})
            assert hello["type"] == "started" and hello["exercise"] == "gait"
            assert hello["course"] == {
                "axis": "x",
                "start": 0.2,
                "finish": 0.8,
                "metres": 4.0,
                "band": 0.02,
            }
            assert "ready_ms" in hello["thresholds"] and hello["target_reps"] is None
            messages = collect_until(ws, lambda m: m["type"] == "trial" and m["trial"] == 2)
            types = [m["type"] for m in messages]
            assert types.count("walk_start") == 2 and types.count("walk_end") == 2
            trials = [m for m in messages if m["type"] == "trial"]
            assert trials[0]["speed_m_s"] == pytest.approx(1.0, abs=0.02)
            assert trials[1]["speed_m_s"] == pytest.approx(0.77, abs=0.02)
            pose = next(m for m in messages if m["type"] == "pose" and m["keypoints"])
            assert pose["phase"] in ("idle", "ready", "walking", "finished")
            ws.send_json({"type": "stop"})
            tail = collect_until(ws, lambda m: m["type"] == "stopped")
            summary = next(m for m in tail if m["type"] == "session_summary")
            assert summary["protocol"] == "gait-4m" and summary["quality"] == "pass"
            assert summary["score"]["selected_trial"] == 1
            assert summary["score"]["selected_speed_m_s"] == pytest.approx(1.0, abs=0.02)
            assert summary["score"]["below_reference"] is False
            assert summary["course"]["metres"] == 4.0
            session_id = summary["session_id"]
        export = client.get(f"/api/sessions/{session_id}/export").json()
        assert export["score"]["selected_speed_m_s"] == summary["score"]["selected_speed_m_s"]
        assert export["protocol"] == "gait-4m"
        with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
            assert start(ws, protocol="gait-4m", course={"axis": "z"})["type"] == "error"
            assert start(ws, protocol="5xsts", course={"start": 0.1})["type"] == "error"
            assert start(ws, protocol="gait-4m", thresholds={"ready_ms": "x"})["type"] == "error"


def test_tug_start_cue_and_summary_with_phase_times(tmp_path):
    frames, _ = tug_trace()
    with walking_client(tmp_path, frames) as client:
        with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
            hello = start(ws, protocol="tug", course={"start": 0.3, "finish": 0.8, "metres": 3})
            assert hello["type"] == "started" and hello["exercise"] == "tug"
            assert hello["course"]["metres"] == 3.0
            assert "seated_drop" in hello["thresholds"] and "turn_band" in hello["thresholds"]
            # Cue once the person is seen seated, as the operator says "Go".
            collect_until(ws, lambda m: m["type"] == "phase" and m["phase"] == "seated")
            ws.send_json({"type": "cue"})
            cue = collect_until(ws, lambda m: m["type"] == "cue")[-1]
            assert cue["accepted"] is True
            messages = collect_until(ws, lambda m: m["type"] == "tug_result")
            phases = [m["phase"] for m in messages if m["type"] == "phase"]
            assert phases[-6:] == [
                "rising",
                "walking_out",
                "turn",
                "walking_back",
                "sitting",
                "seated",
            ]
            result = messages[-1]
            assert result["start_rule"] == "cue" and result["total_s"] > 0
            assert set(result["phases"]) == {
                "rising",
                "walking_out",
                "turn",
                "walking_back",
                "sitting",
            }
            ws.send_json({"type": "stop"})
            tail = collect_until(ws, lambda m: m["type"] == "stopped")
            summary = next(m for m in tail if m["type"] == "session_summary")
            assert summary["protocol"] == "tug" and summary["score"]["complete"]
            assert summary["score"]["total_s"] == result["total_s"]
            assert summary["score"]["above_reference"] is False
            assert summary["quality"] == "pass"
            session_id = summary["session_id"]
        export = client.get(f"/api/sessions/{session_id}/export").json()
        assert export["total_time_ms"] == round(result["total_s"] * 1000)
        assert export["score"]["phases"]["turn"] > 0


def test_store_round_trips_a_session_and_defaults_its_path(tmp_path, monkeypatch):
    monkeypatch.delenv("SECONDHANDS_DB_PATH", raising=False)
    assert resolve_db_path() == resolve_db_path(None) and str(resolve_db_path()).startswith("data")
    monkeypatch.setenv("SECONDHANDS_DB_PATH", str(tmp_path / "custom.sqlite"))
    store = SessionStore()
    assert store.path == tmp_path / "custom.sqlite"
    summary = {
        "type": "session_summary",
        "session_id": "s-1",
        "exercise": "chair_stand",
        "protocol": "cs-30",
        "reps": 2,
        "quality": "pass",
        "duration_ms": 9000,
        "median_inference_ms": 40.0,
        "source": "rules",
    }
    events = [
        {
            "type": "stand",
            "rep": 1,
            "t_ms": 1000,
            "rise_start_ms": 500,
            "rise_ms": 500,
            "flags": [],
        },
        {
            "type": "rep_event",
            "rep": 1,
            "seated_ms": 2500,
            "rise_ms": 500,
            "sit_ms": 700,
            "duration_ms": 2000,
            "flags": [],
            "quality": {"status": "pass"},
        },
        {"type": "phase", "rep": 1, "phase": "seated", "t_ms": 2500},
    ]
    store.save_session(
        summary,
        participant_label="P-B",
        thresholds={"rise_s": 2.0},
        events=events,
        started_at="2026-10-18T10:00:00+00:00",
        runtime="executorch-xnnpack",
        model="yolo11n-pose",
    )
    record = store.get_session("s-1")
    assert record["participant_label"] == "P-B" and record["thresholds"] == {"rise_s": 2.0}
    assert [e["type"] for e in record["events"]] == ["stand", "rep_event"]
    assert store.participants()[0]["role_label"] == "P-B"
    export = store.export_session("s-1")
    assert export["transitions"] == [
        {
            "rep": 1,
            "sit_to_stand_ms": 500,
            "stand_to_sit_ms": 700,
            "duration_ms": 2000,
            "flags": [],
            "quality": "pass",
        }
    ]
    assert export["total_time_ms"] == 9000 and export["model"] == "yolo11n-pose"
    assert json.dumps(export)
    assert store.baseline_for("P-B", "cs-30") is None
    assert store.mark_baseline("s-1")["recorded"] == "2026-10-18"
    assert store.baseline_for("P-B", "cs-30")["reps"] == 2
    with pytest.raises(KeyError):
        store.mark_baseline("missing")


def test_api_port_env_var_is_honoured():
    assert api_port({}) == 8765
    assert api_port({"SECONDHANDS_API_PORT": "8800"}) == 8800
    assert api_port({"SECONDHANDS_API_PORT": "not-a-port"}) == 8765
    assert api_port({"SECONDHANDS_API_PORT": "70000"}) == 8765
