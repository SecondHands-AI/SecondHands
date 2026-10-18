"""Tracker WebSocket, sessions API, and storage, driven by a fake pose backend.

The fake backend replays a synthetic 5xSTS trace (five clean sit-to-stand cycles at
30 frames per second) through the real analysis engine, so the socket must emit five
`stand` events and a `session_summary` with five reps, without any model or camera.
The walking tests replay the synthetic traces from `walk_traces.py` the same way.
"""

import json
import threading
from dataclasses import replace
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


def limb_pose(right_lift=0.0, left_lift=0.0, right_dx=0.0, left_dx=0.0, confidence=0.9):
    """Standing with the feet together; a knee lifted by a fraction of the hip-to-knee
    drop, or an ankle moved sideways by torso lengths (as in `test_steps_balance.py`)."""
    aspect = IMAGE[0] / IMAGE[1]
    joints = {name: (0.5, 0.2, confidence) for name in COCO_JOINTS}
    joints["left_shoulder"] = (0.45, 0.3, confidence)
    joints["right_shoulder"] = (0.55, 0.3, confidence)
    joints["left_hip"] = (0.46, 0.5, confidence)
    joints["right_hip"] = (0.54, 0.5, confidence)
    sides = (("left", left_lift, left_dx, 0.47, -1), ("right", right_lift, right_dx, 0.53, 1))
    for side, lift, dx, x, sign in sides:
        knee_y = 0.5 + 0.2 * (1 - lift)
        ankle_y = min(knee_y + 0.2 * (1 - lift), 1.0)
        joints[f"{side}_knee"] = (x, knee_y, confidence)
        joints[f"{side}_ankle"] = (x + sign * dx * 0.2 / aspect, ankle_y, confidence)
    return Keypoints(
        tuple(joints[name] for name in COCO_JOINTS), IMAGE, 7.5, "fake", "synthetic-pose", 0.95
    )


def hold(seconds, **pose):
    return [limb_pose(**pose)] * int(round(seconds * FPS))


def knee_lift(side, peak=0.7, up_s=0.3, hold_s=0.2, down_s=0.3, rest_s=0.3):
    """One marching step as poses: ramp up, hold, ramp down, rest."""
    up, down = int(round(up_s * FPS)), int(round(down_s * FPS))
    values = [peak * (i + 1) / up for i in range(up)] + [peak] * int(round(hold_s * FPS))
    values += [peak * (1 - (i + 1) / down) for i in range(down)]
    values += [0.0] * int(round(rest_s * FPS))
    return [limb_pose(**{f"{side}_lift": value}) for value in values]


class FakePoseBackend:
    """Replays the synthetic trace (leg-drop values or `Keypoints`), then holds the final
    pose slowly forever."""

    runtime = "fake"
    model = "synthetic-pose"
    instances: list["FakePoseBackend"] = []

    def __init__(self, preview=False, trace=None, fail_open=False, fail_after=None):
        self.preview = preview
        self.fail_after = fail_after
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
        if self.fail_after is not None and self.frames >= self.fail_after:
            raise TimeoutError()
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
    assert detail["thresholds"]["standing_drop"] == 0.65
    export = client.get(f"/api/sessions/{session_id}/export")
    assert export.status_code == 200
    assert export.headers["content-disposition"].endswith(f'"{session_id}.json"')
    record = export.json()
    assert record["participant_label"] == "P-A" and record["protocol"] == "5xsts"
    assert record["reps"] == 5 and record["total_time_ms"] > 0
    assert len(record["transitions"]) == 5
    assert record["transitions"][0]["sit_to_stand_ms"] > 0
    assert record["transitions"][0]["stand_to_sit_ms"] > 0
    # The fifth sit is confirmed only if the replay's frames reach it before `stop` lands;
    # that depends on machine speed, so either outcome is correct.
    last_sit = record["transitions"][4]["stand_to_sit_ms"]
    assert last_sit is None or last_sit > 0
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
    assert list(protocols) == [
        "5xsts",
        "cs-30",
        "step-2min",
        "balance-sbs",
        "balance-knee-lift",
        "balance-side-leg",
        "gait-4m",
        "tug",
    ]  # only the clinical lead's tests; squat is not offered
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
            # Cue once the person is seen, as the operator says "Go". With the leg-drop
            # range learned rather than set, the counter cannot report `seated` before
            # the first rise, so the cue precedes the first phase message.
            collect_until(ws, lambda m: m["type"] == "pose")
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


def pose_client(tmp_path, trace):
    app = create_app(
        tracker_backend_factory=lambda preview=False: FakePoseBackend(preview, trace=trace),
        db_path=tmp_path / "db.sqlite",
        resources=False,
    )
    return TestClient(app)


def test_step_test_protocol_streams_steps_and_stores_the_count(tmp_path):
    # Fifteen standing frames calibrate, then right, left, right, left raises to 0.7 of
    # the hip-to-knee drop: two qualifying right-knee raises (protocol: right count only).
    trace = hold(0.5) + knee_lift("right") + knee_lift("left") + knee_lift("right")
    trace += knee_lift("left") + hold(0.5)
    with pose_client(tmp_path, trace) as client:
        with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
            hello = start(ws, protocol="step-2min")
            assert hello["type"] == "started" and hello["exercise"] == "step_test"
            assert hello["window_s"] == 120.0 and hello["thresholds"]["target_lift"] == 0.5
            messages = collect_until(
                ws, lambda m: m["type"] == "step" and m["side"] == "left" and m["side_count"] == 2
            )
            steps = [m for m in messages if m["type"] == "step"]
            assert [(s["side"], s["counted"], s["rep"]) for s in steps] == [
                ("right", True, 1),
                ("left", False, 1),
                ("right", True, 2),
                ("left", False, 2),
            ]
            assert any(m["type"] == "calibration" for m in messages)
            phases = [m["phase"] for m in messages if m["type"] == "phase"]
            assert phases[:2] == ["ready", "stepping"]
            pose = next(m for m in messages if m["type"] == "pose" and m["keypoints"])
            assert pose["phase"] in ("idle", "ready", "stepping")
            ws.send_json({"type": "stop"})
            tail = collect_until(ws, lambda m: m["type"] == "stopped")
            summary = next(m for m in tail if m["type"] == "session_summary")
            assert summary["protocol"] == "step-2min" and summary["steps"] == 2
            assert summary["reps"] == 2 and summary["left_steps"] == 2
            assert summary["status"] == "stopped_early" and summary["score"]["steps"] == 2
            assert summary["score"]["reference"]["comparison"] == "reference_not_applicable"
            session_id = summary["session_id"]
        detail = client.get(f"/api/sessions/{session_id}").json()
        assert detail["summary"]["steps"] == 2 and detail["reps"] == 2
        assert sum(1 for e in detail["events"] if e["type"] == "step") == 4
        protocols = {p["id"]: p for p in client.get("/api/protocols").json()}
        assert protocols["step-2min"]["window_s"] == 120.0
        assert "target_lift" in protocols["step-2min"]["thresholds"]


def test_side_by_side_balance_protocol_times_the_hold_until_a_step(tmp_path):
    # Feet together for 3 s after calibration, then the right foot steps out.
    trace = hold(0.5) + hold(3.0) + hold(0.5, right_dx=0.6)
    with pose_client(tmp_path, trace) as client:
        with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
            hello = start(ws, protocol="balance-sbs")
            assert hello["variant"] == "side-by-side" and hello["target_s"] == 10.0
            assert hello["thresholds"]["target_s"] == 10.0
            messages = collect_until(ws, lambda m: m["type"] == "hold_end")
            held = messages[-1]
            assert held["side"] == "both" and held["reason"] == "step"
            assert abs(held["held_ms"] - 3000) <= FRAME_MS and held["target_reached"] is False
            assert any(m["type"] == "hold_start" and m["t_ms"] == 500 for m in messages)
            ws.send_json({"type": "stop"})
            tail = collect_until(ws, lambda m: m["type"] == "stopped")
            summary = next(m for m in tail if m["type"] == "session_summary")
            assert summary["protocol"] == "balance-sbs" and summary["variant"] == "side-by-side"
            assert abs(summary["hold_s"]["both"] - 3.0) <= 0.04
            assert summary["holds"]["both"]["reason"] == "step" and summary["quality"] == "pass"
            assert summary["score"]["reference"]["classification"] == "reference_not_applicable"
            session_id = summary["session_id"]
        detail = client.get(f"/api/sessions/{session_id}").json()
        assert [e["type"] for e in detail["events"]] == ["hold_start", "hold_end"]


def test_forward_knee_lift_protocol_times_both_sides(tmp_path):
    thresholds = {"target_s": 1.0}  # a short target keeps the test quick; same rules
    trace = hold(0.5) + hold(1.3, right_lift=0.4) + hold(0.5) + hold(0.6, left_lift=0.4)
    with pose_client(tmp_path, trace + hold(0.5)) as client:
        with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
            hello = start(ws, protocol="balance-knee-lift", thresholds=thresholds)
            assert hello["variant"] == "forward-knee-lift"
            assert hello["thresholds"]["target_s"] == 1.0
            messages = collect_until(ws, lambda m: m["type"] == "hold_end" and m["side"] == "left")
            ends = [m for m in messages if m["type"] == "hold_end"]
            assert [(e["side"], e["reason"], e["target_reached"]) for e in ends] == [
                ("right", "target", True),
                ("left", "foot_down", False),
            ]
            assert ends[0]["held_ms"] == 1000 and abs(ends[1]["held_ms"] - 600) <= FRAME_MS
            phases = [m["phase"] for m in messages if m["type"] == "phase"]
            assert phases[:4] == ["ready_right", "holding_right", "recover_right", "ready_left"]
            ws.send_json({"type": "stop"})
            tail = collect_until(ws, lambda m: m["type"] == "stopped")
            summary = next(m for m in tail if m["type"] == "session_summary")
            assert summary["hold_s"]["right"] == 1.0
            assert abs(summary["hold_s"]["left"] - 0.6) <= 0.04
            assert summary["holds"]["left"]["stance_side"] == "right"
            assert summary["complete"] and not summary["all_targets_reached"]
            assert summary["score"]["protocol"] == "balance-knee-lift"


def test_side_leg_lift_protocol_times_both_sides(tmp_path):
    thresholds = {"target_s": 1.0}
    trace = hold(0.5) + hold(1.3, right_dx=0.5) + hold(0.5) + hold(1.3, left_dx=0.5)
    with pose_client(tmp_path, trace + hold(0.5)) as client:
        with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
            hello = start(ws, protocol="balance-side-leg", thresholds=thresholds)
            assert hello["variant"] == "side-leg-lift"
            messages = collect_until(ws, lambda m: m["type"] == "phase" and m["phase"] == "done")
            ends = [m for m in messages if m["type"] == "hold_end"]
            assert [(e["side"], e["reason"]) for e in ends] == [
                ("right", "target"),
                ("left", "target"),
            ]
            downs = [m for m in messages if m["type"] == "foot_down"]
            assert [d["side"] for d in downs] == ["right", "left"]
            ws.send_json({"type": "stop"})
            tail = collect_until(ws, lambda m: m["type"] == "stopped")
            summary = next(m for m in tail if m["type"] == "session_summary")
            assert summary["hold_s"] == {"right": 1.0, "left": 1.0}
            assert summary["all_targets_reached"]
            assert summary["reps"] == 2 and summary["score"]["complete"]
            session_id = summary["session_id"]
        export = client.get(f"/api/sessions/{session_id}/export").json()
        assert export["protocol"] == "balance-side-leg" and export["reps"] == 2


def test_api_port_env_var_is_honoured():
    assert api_port({}) == 8765
    assert api_port({"SECONDHANDS_API_PORT": "8800"}) == 8800
    assert api_port({"SECONDHANDS_API_PORT": "not-a-port"}) == 8765
    assert api_port({"SECONDHANDS_API_PORT": "70000"}) == 8765


class FakeClassifier:
    """Stands in for the phase `.pte`: reads the newest frame's leg-drop fraction."""

    runtime = "executorch-xnnpack"
    model = "phase-mlp"

    def __init__(self):
        self.forward_ms: list[float] = []
        self.calls = 0
        self.closed = False

    def predict(self, window):
        from secondhands.analysis.phase_features import CLASSES, FEATURES

        self.calls += 1
        self.forward_ms.append(0.05)
        drop = float(window[-len(FEATURES) + FEATURES.index("leg_drop")])
        label = "seated" if drop < 0.3 else "standing" if drop > 0.7 else "rising"
        probabilities = [0.9 if name == label else 0.025 for name in CLASSES]
        return label, probabilities

    @property
    def median_ms(self):
        return 0.05 if self.forward_ms else None

    def close(self):
        self.closed = True


def classifier_client(tmp_path, factory):
    FakePoseBackend.instances = []
    app = create_app(
        tracker_backend_factory=FakePoseBackend,
        tracker_classifier_factory=factory,
        db_path=tmp_path / "db.sqlite",
        resources=False,
    )
    return TestClient(app)


def run_five_stands(ws, **start_overrides):
    assert start(ws, **start_overrides)["type"] == "started"
    messages = collect_until(ws, lambda m: m["type"] == "stand" and m["rep"] == 5)
    ws.send_json({"type": "stop"})
    tail = collect_until(ws, lambda m: m["type"] == "stopped")
    return messages + tail, next(m for m in tail if m["type"] == "session_summary")


def test_phase_classifier_runs_beside_the_rules_without_changing_counts(tmp_path):
    fake = FakeClassifier()
    with classifier_client(tmp_path, lambda: fake) as client:
        with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
            messages, summary = run_five_stands(ws)
        outputs = [m for m in messages if m["type"] == "classifier"]
        assert outputs, "expected classifier messages"
        sample = outputs[-1]
        assert set(sample) >= {
            "label",
            "confidence",
            "rule_phase",
            "agrees",
            "agreement",
            "inference_ms",
            "runtime",
            "model",
        }
        assert sample["runtime"] == "executorch-xnnpack" and sample["model"] == "phase-mlp"
        assert 0 <= sample["agreement"] <= 1 and sample["inference_ms"] == 0.05
        assert {m["label"] for m in outputs} >= {"seated", "standing"}
        times = [m["t_ms"] for m in outputs]
        assert all(b - a >= 200 for a, b in zip(times, times[1:], strict=False))  # <= 5 Hz
        frames = max(m["frame_id"] for m in messages if m["type"] == "pose")
        assert fake.calls <= frames // 2 + 2  # one prediction every stride (2) frames
        assert summary["reps"] == 5 and summary["score"]["complete"]
        assert 0.5 <= summary["classifier_agreement"] <= 1
        assert summary["classifier_median_ms"] == 0.05
        assert summary["classifier_model"] == "phase-mlp"
        assert fake.closed
        session_id = summary["session_id"]
        export = client.get(f"/api/sessions/{session_id}/export").json()
        assert export["reps"] == 5
        assert export["classifier_agreement"] == summary["classifier_agreement"]
        listed = client.get("/api/sessions").json()
        assert listed[0]["classifier_agreement"] == summary["classifier_agreement"]


def test_classifier_counts_match_a_run_without_it(tmp_path):
    with classifier_client(tmp_path / "a", lambda: None) as client:
        with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
            messages, plain = run_five_stands(ws)
        assert not [m for m in messages if m["type"] == "classifier"]
        assert "classifier_agreement" not in plain
        export = client.get(f"/api/sessions/{plain['session_id']}/export").json()
        assert export["classifier_agreement"] is None
    with classifier_client(tmp_path / "b", FakeClassifier) as client:
        with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
            _, with_model = run_five_stands(ws)
    assert with_model["reps"] == plain["reps"]
    assert with_model["score"]["total_s"] == plain["score"]["total_s"]


def test_classifier_load_failure_is_one_non_fatal_error(tmp_path):
    def broken():
        raise FileNotFoundError("missing phase.pte")

    with classifier_client(tmp_path, broken) as client:
        with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
            messages, summary = run_five_stands(ws)
    errors = [m for m in messages if m["type"] == "error"]
    assert len(errors) == 1 and errors[0]["fatal"] is False
    assert "Phase classifier" in errors[0]["message"]
    assert not [m for m in messages if m["type"] == "classifier"]
    assert summary["reps"] == 5


def test_classifier_is_skipped_for_other_protocols(tmp_path):
    calls = []

    def factory():
        calls.append(1)
        return FakeClassifier()

    with classifier_client(tmp_path, factory) as client:
        with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
            assert start(ws, protocol="squat")["type"] == "started"
            ws.send_json({"type": "stop"})
            tail = collect_until(ws, lambda m: m["type"] == "stopped")
    assert calls == [] and not [m for m in tail if m["type"] == "classifier"]


def test_load_phase_classifier_is_off_without_a_model(tmp_path, monkeypatch):
    from secondhands.api import tracker

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv(tracker.PHASE_CLASSIFIER_ENV, raising=False)
    monkeypatch.delenv(tracker.PHASE_BACKEND_ENV, raising=False)
    assert tracker.load_phase_classifier() is None
    monkeypatch.setenv(tracker.PHASE_CLASSIFIER_ENV, "off")
    assert tracker.load_phase_classifier() is None
    monkeypatch.setenv(tracker.PHASE_CLASSIFIER_ENV, str(tmp_path / "missing.pte"))
    with pytest.raises(RuntimeError, match="missing"):
        tracker.load_phase_classifier()
    monkeypatch.delenv(tracker.PHASE_CLASSIFIER_ENV)
    monkeypatch.setenv(tracker.PHASE_BACKEND_ENV, "qnn")
    monkeypatch.setenv("SECONDHANDS_PHASE_PTE", str(tmp_path / "phase_qnn.pte"))
    with pytest.raises(FileNotFoundError, match="SECONDHANDS_PHASE_PTE"):
        tracker.load_phase_classifier()


def test_demo_dir_replays_a_keypoint_trace_without_a_pose_model(tmp_path, monkeypatch):
    """SECONDHANDS_DEMO_DIR/<protocol>.jsonl feeds recorded keypoints straight through."""
    import json

    from secondhands.api.tracker import PoseCameraBackend
    from secondhands.perception.base import COCO_JOINTS, Keypoints

    pose = Keypoints(tuple((0.5, 0.5, 0.9) for _ in COCO_JOINTS), (640, 480), 1.0, "s", "s", 0.9)
    lines = [json.dumps({"captured_ms": i * 33, **pose.to_dict()}) for i in range(3)]
    (tmp_path / "balance-sbs.jsonl").write_text("\n".join(lines) + "\n")
    monkeypatch.setenv("SECONDHANDS_DEMO_DIR", str(tmp_path))
    backend = PoseCameraBackend(preview=True)
    backend.protocol_id = "balance-sbs"
    assert backend.open(0) == 0.0
    keypoints, _, size, preview = backend.frame()
    assert keypoints is not None and size == (640, 480) and preview
    assert backend.runtime == "synthetic-replay"
    backend.close()


def raised_hand_pose(drop: float = 0.3) -> Keypoints:
    """Seated, with the left wrist above the head."""
    base = frontal_pose(drop)
    joints = list(base.joints)
    joints[9] = (0.4, 0.05, 0.9)
    return replace(base, joints=tuple(joints))


def test_hands_free_start_waits_for_a_raised_hand_then_counts_down(tmp_path):
    seated = frontal_pose(0.3)
    trace = [seated] * FPS + [raised_hand_pose()] * int(1.2 * FPS) + [seated] * int(3.5 * FPS)
    trace += sts_signal()
    with pose_client(tmp_path, trace) as client:
        with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
            hello = start(ws, hands_free=True)
            assert hello["type"] == "started"
            assert hello["hands_free"] is True and hello["arming"] == "waiting"
            messages = collect_until(ws, lambda m: m["type"] == "stand" and m["rep"] == 5)
    arming = [m for m in messages if m["type"] == "arming"]
    assert [(m["state"], m["remaining_s"]) for m in arming] == [
        ("countdown", 3),
        ("countdown", 2),
        ("countdown", 1),
        ("go", 0),
    ]
    types = [m["type"] for m in messages]
    go = next(i for i, m in enumerate(messages) if m["type"] == "arming" and m["state"] == "go")
    assert "stand" not in types[:go] and "phase" not in types[:go]
    assert "pose" in types[:go]  # the person sees themselves while waiting
    assert types.count("stand") == 5


def test_a_normal_start_is_not_hands_free(client):
    with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
        hello = start(ws)
        assert hello["hands_free"] is False and hello["arming"] is None


def both_hands_pose(drop: float = 0.3) -> Keypoints:
    base = frontal_pose(drop)
    joints = list(base.joints)
    joints[9] = (0.4, 0.05, 0.9)
    joints[10] = (0.6, 0.05, 0.9)
    return replace(base, joints=tuple(joints))


def test_hands_free_stop_gesture_asks_the_ui_to_stop(tmp_path):
    seated = frontal_pose(0.3)
    trace = [seated] * FPS + [both_hands_pose()] * int(2 * FPS) + [seated] * FPS
    with pose_client(tmp_path, trace) as client:
        with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
            start(ws, hands_free=True)
            messages = collect_until(ws, lambda m: m["type"] == "gesture")
            assert messages[-1]["action"] == "stop"
            assert not any(m["type"] == "arming" for m in messages)  # both hands never start
            ws.send_json({"type": "stop"})
            tail = collect_until(ws, lambda m: m["type"] == "stopped")
            assert any(m["type"] == "session_summary" for m in tail)


def test_record_trace_writes_replayable_joints_only(tmp_path):
    from secondhands.api.tracker import KeypointFileSource

    with pose_client(tmp_path, sts_signal(reps=2)) as client:
        with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
            start(ws, record_trace=True)
            collect_until(ws, lambda m: m["type"] == "stand" and m["rep"] == 2)
            ws.send_json({"type": "stop"})
            tail = collect_until(ws, lambda m: m["type"] == "stopped")
        summary = next(m for m in tail if m["type"] == "session_summary")
        trace = tmp_path / "traces" / summary["trace_file"]
        assert summary["trace_file"] == f"{summary['session_id']}.jsonl" and trace.exists()
        lines = [json.loads(line) for line in trace.read_text().splitlines()]
        assert len(lines) > 30
        assert set(lines[0]) >= {"captured_ms", "keypoints", "image_size"}
        assert not any("preview" in line or "image" in line for line in lines)  # no pixels
        assert KeypointFileSource(trace).records  # the demo replayer reads it back
        detail = client.get(f"/api/sessions/{summary['session_id']}").json()
        assert detail["trace_file"] == summary["trace_file"]


def test_sessions_without_a_trace_write_no_file(tmp_path):
    with pose_client(tmp_path, sts_signal(reps=1)) as client:
        with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
            start(ws)
            collect_until(ws, lambda m: m["type"] == "stand")
            ws.send_json({"type": "stop"})
            tail = collect_until(ws, lambda m: m["type"] == "stopped")
    assert next(m for m in tail if m["type"] == "session_summary")["trace_file"] is None
    assert not (tmp_path / "traces").exists()


def test_reference_time_is_stored_and_compared_in_the_export(tmp_path):
    with pose_client(tmp_path, sts_signal()) as client:
        with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
            start(ws)
            collect_until(ws, lambda m: m["type"] == "stand" and m["rep"] == 5)
            ws.send_json({"type": "stop"})
            tail = collect_until(ws, lambda m: m["type"] == "stopped")
        session_id = tail[-1]["session_id"]
        url = f"/api/sessions/{session_id}/reference"
        assert client.post(url, json={"seconds": 9.75}).json() == {"ok": True, "reference_ms": 9750}
        record = client.get(f"/api/sessions/{session_id}/export").json()
        assert record["reference_time_ms"] == 9750
        assert record["difference_from_reference_ms"] == record["total_time_ms"] - 9750
        assert client.get("/api/sessions").json()[0]["reference_ms"] == 9750
        for bad in ("fast", -1, 0, 5000, True):
            assert client.post(url, json={"seconds": bad}).status_code == 422
        assert (
            client.post("/api/sessions/missing/reference", json={"seconds": 5}).status_code == 404
        )
        assert client.post(url, json={"seconds": None}).json()["reference_ms"] is None


def test_an_older_database_gains_the_new_columns(tmp_path):
    import sqlite3

    path = tmp_path / "old.sqlite"
    with sqlite3.connect(path) as connection:
        connection.executescript(
            "CREATE TABLE sessions (id TEXT PRIMARY KEY, participant_id INTEGER NOT NULL, "
            "protocol TEXT NOT NULL, exercise TEXT NOT NULL, started_at TEXT NOT NULL, "
            "ended_at TEXT NOT NULL, reps INTEGER NOT NULL, duration_ms INTEGER, quality TEXT, "
            "runtime TEXT, model TEXT, median_inference_ms REAL, thresholds TEXT NOT NULL, "
            "summary TEXT NOT NULL, note TEXT NOT NULL DEFAULT '');"
        )
    store = SessionStore(path)
    assert store.list_sessions() == []
    with sqlite3.connect(path) as connection:
        columns = {row[1] for row in connection.execute("PRAGMA table_info(sessions)")}
    assert {"reference_ms", "trace_file"} <= columns


def test_a_camera_failure_mid_session_frees_the_camera_without_the_browser(tmp_path):
    """The browser may never answer the server's close; the lock must still be released."""
    app = create_app(
        tracker_backend_factory=lambda preview=False: FakePoseBackend(preview, fail_after=20),
        db_path=tmp_path / "db.sqlite",
        resources=False,
    )
    with TestClient(app) as client:
        with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
            assert start(ws)["type"] == "started"
            while True:
                message = ws.receive_json()
                if message["type"] == "error":
                    break
            assert message["fatal"] is True
            # The test client stays connected and silent, like a sleeping tab.
            for _ in range(100):
                if client.get("/api/tracker/status").json() == {"busy": False}:
                    break
                sleep(0.05)
            assert client.get("/api/tracker/status").json() == {"busy": False}
            assert client.get("/api/metrics").json()["live"] is None
            assert FakePoseBackend.instances[-1].closed.is_set()


def test_a_browser_that_stops_reading_frees_the_camera(tmp_path, monkeypatch):
    """A send that times out (hidden tab, busy laptop) must not leave the camera locked."""
    from starlette.websockets import WebSocket

    real_send = WebSocket.send_json
    state = {"sent": 0}

    async def stalling_send(self, data, mode="text"):
        state["sent"] += 1
        if state["sent"] > 8:
            raise TimeoutError()
        return await real_send(self, data, mode)

    monkeypatch.setattr(WebSocket, "send_json", stalling_send)
    app = create_app(
        tracker_backend_factory=FakePoseBackend, db_path=tmp_path / "db.sqlite", resources=False
    )
    with TestClient(app) as client:
        with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
            assert start(ws)["type"] == "started"
            for _ in range(100):
                if client.get("/api/tracker/status").json() == {"busy": False}:
                    break
                sleep(0.05)
            assert client.get("/api/tracker/status").json() == {"busy": False}
            kinds = [e["kind"] for e in client.get("/api/logs").json()["events"]]
            assert "browser_stalled" in kinds and "camera_failure" not in kinds
