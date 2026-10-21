"""The browser build's tracker service (`secondhands.browser.service`), run natively.

In the browser it runs under Pyodide; here the same code runs under CPython with
MediaPipe-shaped landmarks synthesised from the tracker tests' frontal pose.
"""

import json

import pytest
from test_tracker_api import FRAME_MS, IMAGE, frontal_pose, sts_signal

from secondhands.browser.service import BrowserService
from secondhands.perception.base import COCO_JOINTS
from secondhands.perception.mediapipe_pose import MEDIAPIPE_TO_COCO

WEIGHTS = "models/phase_mlp/phase_mlp_weights.npz"


def landmarks(drop: float) -> list[list[float]]:
    """33 MediaPipe landmarks whose COCO subset is `frontal_pose(drop)`."""
    out = [[0.5, 0.5, 0.1] for _ in range(33)]
    for coco_index, joint in enumerate(frontal_pose(drop).joints):
        out[MEDIAPIPE_TO_COCO[coco_index]] = list(joint)
    return out


@pytest.fixture
def service(tmp_path):
    return BrowserService(tmp_path / "data", classifier_weights=WEIGHTS)


def run(service, signal, **start):
    context = {
        "runtime": "browser-mediapipe",
        "model": "pose_landmarker_lite",
        "model_load_ms": 812.4,
    }
    messages = service.command(
        {"type": "start", "protocol": "5xsts", "participant_label": "P-B", **start}, context
    )
    for index, drop in enumerate(signal):
        messages += service.frame(landmarks(drop), round(index * FRAME_MS), list(IMAGE), 21.5)
    messages += service.command({"type": "stop"})
    return messages


def body(reply):
    assert reply["status"] == 200, reply
    return (
        json.loads(reply["body"]) if reply["content_type"] == "application/json" else reply["body"]
    )


def test_five_stands_are_counted_stored_and_exported(service):
    messages = run(service, sts_signal() + [0.3] * 30)
    started = messages[0]
    assert started["type"] == "started" and started["runtime"] == "browser-mediapipe"
    assert started["model_load_ms"] == 812.4 and started["participant_label"] == "P-B"
    types = [m["type"] for m in messages]
    assert types.count("stand") == 5
    pose = next(m for m in messages if m["type"] == "pose" and m["keypoints"])
    assert len(pose["keypoints"]) == 17 and pose["inference_ms"] == 21.5
    classifier = next(m for m in messages if m["type"] == "classifier")
    assert classifier["runtime"] == "numpy" and classifier["model"] == "phase-mlp"
    summary = next(m for m in messages if m["type"] == "session_summary")
    assert summary["reps"] == 5 and summary["stored"] is True
    assert summary["classifier_runtime"] == "numpy" and summary["trace_file"]
    assert messages[-1] == {"type": "stopped", "session_id": summary["session_id"]}

    sessions = body(service.request("GET", "/api/sessions"))
    assert [s["id"] for s in sessions] == [summary["session_id"]]
    exported = service.request("GET", f"/api/sessions/{summary['session_id']}/export")
    assert exported["filename"] == f"{summary['session_id']}.json"
    assert len(body(exported)["transitions"]) == 5
    trace = body(
        service.request(
            "GET", f"/api/sessions/{summary['session_id']}/trace", {"max_frames": "100"}
        )
    )
    assert trace["total_frames"] == len(sts_signal()) + 30 and len(trace["frames"]) <= 100
    raw = service.request("GET", f"/api/sessions/{summary['session_id']}/trace.jsonl")
    assert raw["content_type"] == "application/x-ndjson"
    assert len(raw["body"].splitlines()) == trace["total_frames"]
    assert json.loads(raw["body"].splitlines()[0])["runtime"] == "browser-mediapipe"
    csv = body(service.request("GET", "/api/analysis/sessions.csv"))
    assert csv.splitlines()[0].startswith("session_id,participant_label,protocol")
    assert body(service.request("GET", "/api/analysis"))["sessions"] == 1


def test_landmarks_map_to_the_same_coco_joints_as_the_laptop_backend(service):
    service.command({"type": "start", "protocol": "5xsts"}, {})
    pose = next(
        m for m in service.frame(landmarks(0.3), 0, list(IMAGE), 5.0) if m["type"] == "pose"
    )
    expected = [[round(x, 4), round(y, 4), round(c, 3)] for x, y, c in frontal_pose(0.3).joints]
    assert pose["keypoints"] == expected and len(COCO_JOINTS) == 17


def test_nobody_in_view_still_streams_pose_messages(service):
    service.command({"type": "start", "protocol": "balance-sbs"}, {})
    messages = service.frame(None, 0, list(IMAGE), 4.0)
    assert messages[0]["type"] == "pose" and messages[0]["keypoints"] is None


def test_second_start_is_busy_and_bad_commands_are_rejected(service):
    assert service.command({"type": "start", "protocol": "5xsts"}, {})[0]["type"] == "started"
    busy = service.command({"type": "start", "protocol": "5xsts"}, {})[0]
    assert busy["type"] == "error" and busy["status"] == 409
    assert body(service.request("GET", "/api/tracker/status")) == {"busy": True}
    service.command({"type": "stop"})
    bad = service.command({"type": "start", "protocol": "nope"}, {})[0]
    assert bad["type"] == "error" and "Unknown protocol" in bad["message"]
    named = service.command(
        {"type": "start", "protocol": "5xsts", "participant_label": "x" * 40}, {}
    )[0]
    assert named["type"] == "error"
    assert service.command({"type": "ping"}) == [{"type": "pong"}]
    assert service.command({"type": "cue"})[0]["type"] == "error"


def test_baseline_note_reference_review_and_delete(service):
    run(service, sts_signal(reps=2))
    session_id = body(service.request("GET", "/api/sessions"))[0]["id"]
    assert service.command({"type": "mark_baseline"})[0]["type"] == "baseline"
    assert service.command({"type": "note", "text": "steady"})[0] == {
        "type": "noted",
        "session_id": session_id,
    }
    assert (
        body(
            service.request("POST", f"/api/sessions/{session_id}/reference", body={"seconds": 9.5})
        )["reference_ms"]
        == 9500
    )
    assert body(
        service.request(
            "POST", f"/api/sessions/{session_id}/review", body={"status": "accepted", "note": ""}
        )
    ) == {"ok": True}
    record = body(service.request("GET", f"/api/sessions/{session_id}"))
    assert record["note"] == "steady" and record["reference_ms"] == 9500
    # The next session for the same person and test carries the baseline.
    started = service.command(
        {"type": "start", "protocol": "5xsts", "participant_label": "P-B"}, {}
    )[0]
    assert started["baseline"]["session_id"] == session_id
    service.command({"type": "stop"})
    kinds = body(service.request("GET", "/api/logs"))["kinds"]
    assert kinds["session_start"] == 2 and kinds["session_reviewed"] == 1
    deleted = body(service.request("POST", "/api/sessions/delete", body={"ids": [session_id]}))
    assert deleted == {"deleted": [session_id]}
    assert (service.store.traces_dir / "deleted").is_dir()


def test_logs_survive_a_reload(service, tmp_path):
    run(service, sts_signal(reps=1))
    reloaded = BrowserService(tmp_path / "data")
    kinds = body(reloaded.request("GET", "/api/logs"))["kinds"]
    assert kinds["session_start"] == 1 and kinds["session_stop"] == 1
    assert len(body(reloaded.request("GET", "/api/sessions"))) == 1


def test_unknown_routes_and_bad_bodies(service):
    assert service.request("GET", "/api/sessions/missing")["status"] == 404
    assert service.request("GET", "/api/nothing")["status"] == 404
    assert service.request("POST", "/api/sessions/delete", body={"ids": []})["status"] == 422
    assert body(service.request("GET", "/api/health"))["status"] == "ok"
    protocols = body(service.request("GET", "/api/protocols"))
    assert [p["id"] for p in protocols][:2] == ["5xsts", "cs-30"] and len(protocols) == 8
    assert body(service.request("GET", "/api/metrics"))["hardware"] is None
