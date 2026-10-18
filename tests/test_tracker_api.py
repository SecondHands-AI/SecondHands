"""Tracker service tests with the synthetic replay backend and a scripted fake camera backend."""

import base64
from threading import Event, Timer

import pytest

pytest.importorskip("fastapi", reason="Install the dashboard extra for API tests")
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from secondhands.api.app import create_app
from secondhands.perception.base import Frame
from secondhands.perception.replay import ReplayBackend

ORIGIN = {"origin": "http://localhost:5173"}
BAD_ORIGIN = {"origin": "https://other.test"}


class FakeCamera(ReplayBackend):
    """The replay script with JPEG bytes and a real-camera label, for recording tests."""

    source = "camera"
    runtime = "fake-camera"
    model = "fake-pose"

    def __init__(self):
        super().__init__()
        self.closed = Event()
        self.entered = Event()
        self.release = Event()
        self.release.set()
        self.fail = False

    def frame(self):
        self.entered.set()
        self.release.wait(3)
        if self.fail:
            raise LookupError("Native processing failure at C:\\private\\path")
        frame = super().frame()
        return Frame(
            frame.frame_id,
            frame.captured_ms,
            frame.keypoints,
            frame.width,
            frame.height,
            7.5,
            b"\xff\xd8JPEG" + frame.frame_id.to_bytes(4, "big"),
        )

    def close(self):
        super().close()
        self.closed.set()


class MissingModel(FakeCamera):
    def open(self, camera_index):
        raise FileNotFoundError("Missing MediaPipe Pose model. Run `download-pose-model`.")


@pytest.fixture
def harness(tmp_path):
    backends = []

    def factory(source):
        backend = FakeCamera() if source == "camera" else ReplayBackend()
        backends.append(backend)
        return backend

    app = create_app(
        tracker_backend_factory=factory,
        store_path=tmp_path / "records.sqlite",
        media_dir=tmp_path / "media",
    )
    with TestClient(app) as client:
        yield client, backends, tmp_path / "media"


def open_attempt(ws, source="replay", record=False, **extra):
    ws.send_json(
        {
            "type": "open",
            "source": source,
            "camera_index": 0,
            "record": record,
            "participant": "Participant",
            "protocol_id": "5xsts",
            **extra,
        }
    )
    return ws.receive_json()


def pull(ws, count=1):
    """Request frames one at a time; rep events that ride along with a pose are skipped."""
    message = None
    for _ in range(count):
        ws.send_json({"type": "frame"})
        message = ws.receive_json()
        while message["type"] == "rep_event":
            message = ws.receive_json()
        assert message["type"] == "pose", message
    return message


def drain(ws):
    """Absorb replies to frame requests sent after the attempt ended."""
    ws.send_json({"type": "ping"})
    while ws.receive_json()["type"] != "pong":
        pass


def capture(ws, position):
    ws.send_json({"type": "capture_reference", "position": position})
    return ws.receive_json()


def setup_references(ws):
    pull(ws, 8)
    seated = capture(ws, "seated")
    pull(ws, 8)
    standing = capture(ws, "standing")
    pull(ws, 8)
    return seated, standing


def run_to_summary(ws, limit=300):
    messages = []
    for _ in range(limit):
        ws.send_json({"type": "frame"})
        while True:
            message = ws.receive_json()
            messages.append(message)
            if message["type"] == "session_summary":
                return messages
            if message["type"] in ("pose", "busy", "discarded", "error"):
                break
    raise AssertionError("No summary")


def test_tracker_requires_an_allowed_origin(harness):
    client, _, _ = harness
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/api/tracker", headers=BAD_ORIGIN):
            pass


def test_protocol_list_and_ping(harness):
    client, _, _ = harness
    protocols = client.get("/api/protocols").json()
    assert isinstance(protocols, list) and protocols[0]["id"] == "5xsts"
    assert protocols[0]["draft"] is True and protocols[0]["target_reps"] == 5
    assert client.get("/api/sessions").json() == []
    with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
        ws.send_json({"type": "ping"})
        assert ws.receive_json() == {"type": "pong"}
        ws.send_json({"type": "frame"})
        assert ws.receive_json()["type"] == "error"


def test_replay_attempt_completes_persists_and_exports(harness):
    client, backends, media = harness
    with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
        opened = open_attempt(ws)
        assert opened["type"] == "opened" and opened["source"] == "replay"
        assert opened["runtime"] == "synthetic-replay" and "synthetic" in opened["model"]
        assert opened["protocol"]["version"] == "draft-1"
        session_id = opened["session_id"]
        first = pull(ws)
        assert first["preview"] is None and first["source"] == "replay"
        assert first["phase"] == "unknown" and first["features"]["relative_hip_height"] is None
        assert len(first["keypoints"]) == 17 and first["quality"]["valid"] is True
        seated, standing = setup_references(ws)
        assert seated["type"] == "reference" and seated["reference"]["position"] == "seated"
        assert seated["reference"]["accepted"] is True and seated["reference"]["keypoints"] == []
        assert (
            seated["reference"]["image_url"] is None and seated["reference"]["source"] == "replay"
        )
        assert standing["reference"]["features"]["relative_hip_height"] == 1.0
        ready = pull(ws)
        assert ready["phase"] == "seated" and ready["elapsed_ms"] == 0
        ws.send_json({"type": "start"})
        started = ws.receive_json()
        assert started["type"] == "started" and started["session_id"] == session_id
        assert isinstance(started["cue_ms"], int)
        messages = run_to_summary(ws)
        types = [m["type"] for m in messages if m["type"] != "busy"]
        assert "error" not in types
        events = [m for m in messages if m["type"] == "rep_event"]
        assert [e["rep"] for e in events if e["phase"] == "standing"] == [1, 2, 3, 4, 5]
        assert types.index("session_summary") == len(types) - 1
        assert types[-2] == "rep_event"
        summary = messages[-1]
        assert summary["outcome"] == "COMPLETE" and summary["reps"] == 5 and summary["cycles"] == 4
        assert summary["completion_ms"] == events[-1]["t_ms"]
        assert summary["recorded"] is False and summary["review_status"] == "pending"
        assert summary["baseline"] is False and summary["form_score"] is None
        poses = [m for m in messages if m["type"] == "pose"]
        assert poses[-1]["reps"] == 4 or poses[-1]["reps"] == 5
        assert max(p["elapsed_ms"] for p in poses) >= summary["completion_ms"]
        assert backends[0].opened is False
        # The socket stays open for another attempt.
        drain(ws)
        assert open_attempt(ws)["type"] == "opened"
        ws.send_json({"type": "stop"})
        assert ws.receive_json()["outcome"] == "INTERRUPTED"
    assessment = client.get(f"/api/sessions/{session_id}").json()
    assert assessment["schema_version"] == 1 and assessment["outcome"] == "COMPLETE"
    assert assessment["protocol"]["id"] == "5xsts" and len(assessment["references"]) == 2
    assert len(assessment["events"]) == 9 and assessment["events"][0]["type"] == "rep_event"
    assert assessment["trace"] and "keypoints" not in assessment["trace"][0]
    assert assessment["recording"] is None and assessment["baseline_summary"] is None
    assert assessment["review"] == {"notes": "", "decisions": {}, "manual_observations": []}
    listing = client.get("/api/sessions").json()
    assert [s["outcome"] for s in listing] == ["INTERRUPTED", "COMPLETE"]
    assert "events" not in listing[0]
    export = client.get(f"/api/sessions/{session_id}/export")
    assert export.headers["content-disposition"].startswith("attachment;")
    body = export.json()
    assert body["session_id"] == session_id and body["export"]["excludes"] == ["images", "frames"]
    assert "preview" not in export.text and "base64" not in export.text


def test_camera_attempt_with_consent_records_frames_and_reference_images(harness):
    client, backends, media = harness
    with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
        opened = open_attempt(ws, "camera", record=True)
        session_id = opened["session_id"]
        assert opened["runtime"] == "fake-camera"
        first = pull(ws)
        assert base64.b64decode(first["preview"]).startswith(b"\xff\xd8JPEG")
        assert first["inference_ms"] == 7.5
        seated, standing = setup_references(ws)
        assert (
            seated["reference"]["image_url"] == f"/api/sessions/{session_id}/references/seated.jpg"
        )
        assert len(seated["reference"]["keypoints"]) == 17
        image = client.get(seated["reference"]["image_url"])
        assert image.status_code == 200 and image.headers["content-type"] == "image/jpeg"
        assert image.content.startswith(b"\xff\xd8JPEG")
        assert client.get(f"/api/sessions/{session_id}/frames").status_code == 404
        ws.send_json({"type": "start"})
        cue = ws.receive_json()["cue_ms"]
        pull(ws, 12)
        ws.send_json({"type": "stop"})
        summary = ws.receive_json()
        assert summary["type"] == "session_summary" and summary["outcome"] == "INTERRUPTED"
        assert summary["completion_ms"] is None and summary["elapsed_ms"] == 1200
        assert summary["recorded"] is True
        assert backends[0].closed.is_set()
    assessment = client.get(f"/api/sessions/{session_id}").json()
    recording = assessment["recording"]
    assert recording["format"] == "frames" and recording["frame_count"] == 12
    assert recording["url"] == f"/api/sessions/{session_id}/frames"
    assert recording["duration_ms"] == 1100
    assert assessment["trace"][0]["keypoints"] and assessment["trace"][0]["t_ms"] == 100
    assert assessment["consent"] == {"recording": True, "scope": "clinical review only"}
    time_map = client.get(recording["url"]).json()
    assert [entry["t_ms"] for entry in time_map] == list(range(100, 1300, 100))
    assert all(entry["t_ms"] + cue >= cue for entry in time_map)
    frame = client.get(f"/api/sessions/{session_id}/frame", params={"t_ms": 250})
    assert frame.status_code == 200 and frame.headers["x-frame-t-ms"] == "200"
    assert frame.content.startswith(b"\xff\xd8JPEG")
    assert client.get(f"/api/sessions/{session_id}/frame", params={"t_ms": 50}).status_code == 404
    assert (media / session_id / "frames" / "000000.jpg").is_file()
    assert client.get(f"/api/sessions/{session_id}/references/standing.jpg").status_code == 200
    assert client.get(f"/api/sessions/{session_id}/references/other.jpg").status_code == 404
    assert client.get("/api/sessions/../etc/references/seated.jpg").status_code in (404, 422)


def test_camera_attempt_without_consent_saves_no_media(harness):
    client, backends, media = harness
    with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
        session_id = open_attempt(ws, "camera", record=False)["session_id"]
        seated, _ = setup_references(ws)
        assert seated["reference"]["image_url"] is None and seated["reference"]["keypoints"] == []
        ws.send_json({"type": "start"})
        ws.receive_json()
        pull(ws, 5)
        ws.send_json({"type": "pause"})
        summary = ws.receive_json()
        assert summary["outcome"] == "INTERRUPTED" and summary["recorded"] is False
    assert not (media / session_id).exists()
    assessment = client.get(f"/api/sessions/{session_id}").json()
    assert assessment["recording"] is None
    assert all("keypoints" not in point for point in assessment["trace"])
    assert client.get(f"/api/sessions/{session_id}/references/seated.jpg").status_code == 404


def test_disconnect_finalizes_interrupted_attempt_and_releases_camera(harness):
    client, backends, _ = harness
    with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
        session_id = open_attempt(ws, "camera")["session_id"]
        setup_references(ws)
        ws.send_json({"type": "start"})
        ws.receive_json()
        pull(ws, 3)
    assert backends[0].closed.wait(1)
    record = client.get(f"/api/sessions/{session_id}").json()
    assert record["outcome"] == "INTERRUPTED" and record["elapsed_ms"] == 300
    assert "Connection closed" in record["reasons"][0]
    # The camera owner was released: a new camera attempt can open.
    with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
        assert open_attempt(ws, "camera")["type"] == "opened"


def test_stop_during_setup_persists_an_interrupted_attempt(harness):
    client, _, _ = harness
    with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
        session_id = open_attempt(ws)["session_id"]
        pull(ws, 2)
        ws.send_json({"type": "stop"})
        summary = ws.receive_json()
        assert summary["outcome"] == "INTERRUPTED" and summary["elapsed_ms"] == 0
    record = client.get(f"/api/sessions/{session_id}").json()
    assert record["events"] == [] and record["references"] == []
    assert record["reasons"] == ["Stopped by the operator"]


def test_inflight_work_is_bounded_and_stop_waits_for_it(harness):
    client, backends, _ = harness
    with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
        open_attempt(ws, "camera")
        backend = backends[0]
        backend.release.clear()
        ws.send_json({"type": "frame"})
        assert backend.entered.wait(1)
        ws.send_json({"type": "frame"})
        assert ws.receive_json()["type"] == "busy"
        ws.send_json({"type": "ping"})
        assert ws.receive_json()["type"] == "pong"
        ws.send_json({"type": "stop"})
        assert not backend.closed.is_set()
        backend.release.set()
        responses = [ws.receive_json(), ws.receive_json()]
        assert [r["type"] for r in responses] == ["discarded", "session_summary"]
        assert backend.closed.wait(1)


def test_camera_failures_are_actionable_and_release_the_owner(harness):
    client, backends, _ = harness
    app = client.app
    with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
        assert app is not None
        ws.send_json({"type": "open", "source": "camera", "camera_index": "zero"})
        rejected = ws.receive_json()
        assert rejected["type"] == "error" and rejected["fatal"] is False
        assert "Camera index" in rejected["message"]
        ws.send_json({"type": "open", "source": "file"})
        assert "camera or replay" in ws.receive_json()["message"]
        # Failure during an attempt ends it INCOMPLETE and reports without local paths.
        open_attempt(ws, "camera")
        setup_references(ws)
        ws.send_json({"type": "start"})
        ws.receive_json()
        backends[-1].fail = True
        ws.send_json({"type": "frame"})
        failure = ws.receive_json()
        assert failure["type"] == "error" and failure["fatal"] is True
        assert "Capture failed" in failure["message"] and "C:\\" not in failure["message"]
        summary = ws.receive_json()
        assert summary["type"] == "session_summary" and summary["outcome"] == "INCOMPLETE"
        assert backends[-1].closed.is_set()
        assert open_attempt(ws, "camera")["type"] == "opened"


def test_missing_model_error_names_the_download_command(tmp_path):
    app = create_app(
        tracker_backend_factory=lambda source: MissingModel(),
        store_path=tmp_path / "records.sqlite",
        media_dir=tmp_path / "media",
    )
    with TestClient(app) as client:
        with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
            response = open_attempt(ws, "camera")
            assert response["type"] == "error" and "download-pose-model" in response["message"]
            # The camera owner was released by the failed open.
            assert open_attempt(ws, "camera")["type"] == "error"
        assert client.get("/api/sessions").json() == []


def test_camera_owner_is_shared_with_the_dashboard(tmp_path):
    class DashboardBackend:
        def open(self, index):
            return 1.0

        def frame(self):
            raise AssertionError("not pulled")

        def close(self):
            pass

    app = create_app(
        backend_factory=DashboardBackend,
        tracker_backend_factory=lambda source: FakeCamera(),
        store_path=tmp_path / "records.sqlite",
        media_dir=tmp_path / "media",
    )
    with TestClient(app) as shared:
        with shared.websocket_connect("/api/session", headers=ORIGIN) as dashboard:
            dashboard.send_json({"type": "start", "camera_index": 0})
            assert dashboard.receive_json()["type"] == "started"
            with shared.websocket_connect("/api/tracker", headers=ORIGIN) as tracker:
                response = open_attempt(tracker, "camera")
                assert response["type"] == "error" and "in use" in response["message"]
                assert open_attempt(tracker, "replay")["type"] == "opened"
                tracker.send_json({"type": "stop"})
                tracker.receive_json()
            dashboard.send_json({"type": "stop"})
            assert dashboard.receive_json()["type"] == "stopped"
            with shared.websocket_connect("/api/tracker", headers=ORIGIN) as tracker:
                assert open_attempt(tracker, "camera")["type"] == "opened"


def test_reference_and_start_rejections_keep_the_socket_usable(harness):
    client, _, _ = harness
    with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
        open_attempt(ws)
        ws.send_json({"type": "start"})
        rejected = ws.receive_json()
        assert rejected["type"] == "error" and "references" in rejected["message"]
        pull(ws, 1)
        assert "hold still" in capture(ws, "seated")["message"]
        pull(ws, 8)
        assert "full stand" in capture(ws, "standing")["message"]
        assert capture(ws, "seated")["type"] == "reference"
        # Replay now presents the standing pose for the next capture.
        assert pull(ws, 8)["features"]["hip_height"] == pytest.approx(0.5)
        assert capture(ws, "seated")["type"] == "error"
        assert capture(ws, "standing")["type"] == "reference"
        assert pull(ws, 8)["phase"] == "seated"
        ws.send_json({"type": "start"})
        assert ws.receive_json()["type"] == "started"


def test_select_protocol_ends_the_attempt_and_applies_overrides(harness):
    client, _, _ = harness
    with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
        session_id = open_attempt(ws)["session_id"]
        setup_references(ws)
        ws.send_json({"type": "select_protocol", "id": "5xsts", "overrides": {"confirm_ms": 0}})
        summary = ws.receive_json()
        assert summary["type"] == "session_summary" and summary["outcome"] == "INTERRUPTED"
        selected = ws.receive_json()
        assert selected["type"] == "protocol_selected"
        assert selected["protocol"]["thresholds"]["confirm_ms"] == 0
        ws.send_json({"type": "select_protocol", "id": "5xsts", "overrides": {"confirm_ms": -5}})
        assert ws.receive_json()["type"] == "error"
        ws.send_json({"type": "select_protocol", "id": "unknown"})
        assert ws.receive_json()["type"] == "error"
        opened = open_attempt(ws)
        assert opened["protocol"]["overrides"] == {"confirm_ms": 0}
        assert opened["session_id"] != session_id
    assert client.get(f"/api/sessions/{session_id}").json()["reasons"] == [
        "Protocol changed before the attempt finished"
    ]


def completed_session(client):
    with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
        session_id = open_attempt(ws)["session_id"]
        setup_references(ws)
        ws.send_json({"type": "start"})
        ws.receive_json()
        messages = run_to_summary(ws)
    return session_id, [m for m in messages if m["type"] == "rep_event"]


def test_review_round_trips_and_preserves_history(harness):
    client, _, _ = harness
    session_id, events = completed_session(client)
    url = f"/api/sessions/{session_id}/review"
    first = {
        "notes": "Clean attempt",
        "decisions": {events[0]["id"]: "confirmed", events[1]["id"]: "dismissed"},
        "manual_observations": [{"id": "m1", "t_ms": 1500, "text": "Arms uncrossed briefly"}],
    }
    reviewed = client.put(url, json=first, headers=ORIGIN).json()
    assert reviewed["review_status"] == "reviewed" and reviewed["review"] == first
    assert reviewed["review_history"] == [] and reviewed["events"] == [
        {**e} for e in client.get(f"/api/sessions/{session_id}").json()["events"]
    ]
    second = {"notes": "Amended", "decisions": {}, "manual_observations": []}
    amended = client.put(url, json=second, headers=ORIGIN).json()
    assert amended["review"] == second
    assert len(amended["review_history"]) == 1
    assert amended["review_history"][0]["review"] == first
    assert amended["outcome"] == "COMPLETE" and amended["reps"] == 5
    assert client.get("/api/sessions").json()[0]["review_status"] == "reviewed"
    assert client.put(url, json={"decisions": {"nope": "confirmed"}}).status_code == 422
    assert client.put(url, json={"decisions": {events[0]["id"]: "maybe"}}).status_code == 422
    assert client.put(url, json={"notes": 5}).status_code == 422
    assert client.put(url, json=[1]).status_code == 422
    assert (
        client.put(url, content=b"{bad", headers={"content-type": "application/json"}).status_code
        == 422
    )
    bad_manual = {"manual_observations": [{"id": "x", "t_ms": "soon", "text": "t"}]}
    assert client.put(url, json=bad_manual).status_code == 422
    assert client.put("/api/sessions/" + "0" * 32 + "/review", json=second).status_code == 404


def test_mutations_reject_foreign_origins(harness):
    client, _, _ = harness
    session_id, _ = completed_session(client)
    body = {"notes": "x", "decisions": {}, "manual_observations": []}
    assert (
        client.put(f"/api/sessions/{session_id}/review", json=body, headers=BAD_ORIGIN).status_code
        == 403
    )
    assert (
        client.post(f"/api/sessions/{session_id}/baseline", headers=BAD_ORIGIN).status_code == 403
    )
    assert client.delete(f"/api/sessions/{session_id}", headers=BAD_ORIGIN).status_code == 403
    assert client.get(f"/api/sessions/{session_id}").json()["review_status"] == "pending"
    assert client.post(f"/api/sessions/{session_id}/baseline", headers=ORIGIN).json() == {
        "ok": True
    }
    assert client.delete(f"/api/sessions/{session_id}", headers=ORIGIN).json() == {"ok": True}


def test_baseline_marks_one_session_per_participant_and_protocol(harness):
    client, _, _ = harness
    first, _ = completed_session(client)
    second, _ = completed_session(client)
    assert client.post(f"/api/sessions/{first}/baseline").json() == {"ok": True}
    listing = client.get("/api/sessions").json()
    assert {s["session_id"]: s["baseline"] for s in listing} == {first: True, second: False}
    assessment = client.get(f"/api/sessions/{second}").json()
    assert assessment["baseline"] is False
    assert assessment["baseline_summary"]["session_id"] == first
    assert assessment["baseline_summary"]["baseline"] is True
    assert "events" not in assessment["baseline_summary"]
    assert client.get(f"/api/sessions/{first}").json()["baseline_summary"] is None
    # Saving a review must not delete the baseline via SQLite REPLACE cascades.
    assert (
        client.put(f"/api/sessions/{first}/review", json={"notes": "Reviewed"}).status_code == 200
    )
    assert client.get(f"/api/sessions/{first}").json()["baseline"] is True
    client.post(f"/api/sessions/{second}/baseline")
    assert client.get(f"/api/sessions/{first}").json()["baseline"] is False
    assert client.post("/api/sessions/" + "f" * 32 + "/baseline").status_code == 404


def test_delete_removes_record_and_managed_media(harness):
    client, _, media = harness
    with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
        session_id = open_attempt(ws, "camera", record=True)["session_id"]
        setup_references(ws)
        ws.send_json({"type": "start"})
        ws.receive_json()
        pull(ws, 4)
        ws.send_json({"type": "stop"})
        ws.receive_json()
    assert (media / session_id).is_dir()
    assert client.delete(f"/api/sessions/{session_id}").json() == {"ok": True}
    assert not (media / session_id).exists()
    assert client.get(f"/api/sessions/{session_id}").status_code == 404
    assert client.get(f"/api/sessions/{session_id}/frames").status_code == 404
    assert client.delete(f"/api/sessions/{session_id}").status_code == 404
    assert client.delete("/api/sessions/not-a-session").status_code == 404
    assert client.get("/api/sessions").json() == []


def test_replay_and_fake_camera_share_the_engine_results(harness):
    client, _, _ = harness
    results = {}
    for source in ("replay", "camera"):
        with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
            session_id = open_attempt(ws, source)["session_id"]
            setup_references(ws)
            ws.send_json({"type": "start"})
            ws.receive_json()
            run_to_summary(ws)
        record = client.get(f"/api/sessions/{session_id}").json()
        results[source] = (
            record["outcome"],
            record["completion_ms"],
            [(e["rep"], e["phase"], e["t_ms"]) for e in record["events"]],
        )
    assert results["replay"] == results["camera"]
    assert results["replay"][0] == "COMPLETE"


def test_active_attempt_cannot_be_reviewed_deleted_or_marked_baseline(harness):
    client, _, _ = harness
    with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
        session_id = open_attempt(ws)["session_id"]
        url = f"/api/sessions/{session_id}"
        assert client.delete(url).status_code == 409
        assert client.put(url + "/review", json={"notes": "Too early"}).status_code == 409
        assert client.post(url + "/baseline").status_code == 409
        ws.send_json({"type": "stop"})
        assert ws.receive_json()["outcome"] == "INTERRUPTED"
        assert client.post(url + "/baseline").status_code == 422
        assert client.put(url + "/review", json={"notes": "Stopped"}).status_code == 200
        assert client.delete(url).status_code == 200


def test_manual_observation_cannot_be_outside_the_attempt(harness):
    client, _, _ = harness
    session_id, _ = completed_session(client)
    for timestamp in (-1, 999999, True):
        body = {"manual_observations": [{"id": "m1", "t_ms": timestamp, "text": "Note"}]}
        assert client.put(f"/api/sessions/{session_id}/review", json=body).status_code == 422


def test_baseline_does_not_compare_synthetic_and_camera_results(harness):
    client, _, _ = harness
    baseline_id, _ = completed_session(client)
    assert client.post(f"/api/sessions/{baseline_id}/baseline").status_code == 200
    with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
        session_id = open_attempt(ws, "camera")["session_id"]
        setup_references(ws)
        ws.send_json({"type": "start"})
        ws.receive_json()
        run_to_summary(ws)
    assert client.get(f"/api/sessions/{session_id}").json()["baseline_summary"] is None


def test_failed_final_save_never_announces_a_saved_summary_and_releases_camera(
    harness, monkeypatch
):
    from secondhands.storage.db import Store

    original = Store.save

    def fail_final_save(self, document):
        if document["reasons"] != ["Attempt in progress"]:
            raise OSError("Disk full")
        return original(self, document)

    monkeypatch.setattr(Store, "save", fail_final_save)
    client, backends, _ = harness
    with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
        open_attempt(ws, "camera")
        ws.send_json({"type": "stop"})
        message = ws.receive_json()
        assert message["type"] == "error" and "could not be saved" in message["message"]
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()
    assert backends[0].closed.wait(2)
    with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
        assert open_attempt(ws, "camera")["type"] == "opened"


def test_backend_constructor_failure_releases_camera(tmp_path):
    calls = 0

    def factory(source):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("Pose backend is not configured")
        return FakeCamera()

    app = create_app(tracker_backend_factory=factory, store_path=tmp_path / "records.sqlite")
    with TestClient(app) as client, client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
        assert "not configured" in open_attempt(ws, "camera")["message"]
        assert open_attempt(ws, "camera")["type"] == "opened"


def test_disconnect_during_camera_open_closes_it_and_releases_ownership(tmp_path):
    class SlowCamera(FakeCamera):
        def open(self, index):
            self.entered.set()
            self.release.wait(3)
            return super().open(index)

    backend = SlowCamera()
    backend.release.clear()
    app = create_app(
        tracker_backend_factory=lambda source: backend,
        store_path=tmp_path / "records.sqlite",
    )
    with TestClient(app) as client:
        timer = Timer(0.5, backend.release.set)
        timer.start()
        try:
            with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
                ws.send_json({"type": "open", "source": "camera"})
                assert backend.entered.wait(2)
            assert backend.closed.wait(3)
            with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
                assert open_attempt(ws, "camera")["type"] == "opened"
        finally:
            backend.release.set()
            timer.join()


def test_disconnect_during_worker_finalization_waits_for_save_and_camera_close(
    harness, monkeypatch
):
    from secondhands.storage.db import Store

    original = Store.save
    saving, release = Event(), Event()

    def slow_save(self, document):
        if document["outcome"] == "INCOMPLETE":
            saving.set()
            release.wait(3)
        return original(self, document)

    monkeypatch.setattr(Store, "save", slow_save)
    client, backends, _ = harness
    timer = Timer(1, release.set)
    try:
        with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
            session_id = open_attempt(ws, "camera")["session_id"]
            setup_references(ws)
            ws.send_json({"type": "start"})
            ws.receive_json()
            pull(ws, 4)
            backends[0].fail = True
            ws.send_json({"type": "frame"})
            assert ws.receive_json()["fatal"] is True
            assert saving.wait(2)
            timer.start()
        assert backends[0].closed.wait(3)
        record = client.get(f"/api/sessions/{session_id}").json()
        assert record["outcome"] == "INCOMPLETE" and len(record["trace"]) == 4
        assert client.delete(f"/api/sessions/{session_id}").status_code == 200
        with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
            assert open_attempt(ws, "camera")["type"] == "opened"
    finally:
        release.set()
        if timer.ident is not None:
            timer.join()


def test_final_document_error_still_releases_camera_and_record_guard(harness, monkeypatch):
    from secondhands.api.tracker import Attempt

    original = Attempt.document

    def fail_ended_document(self):
        if self.engine.state == "ended":
            raise ValueError("Broken document")
        return original(self)

    monkeypatch.setattr(Attempt, "document", fail_ended_document)
    client, backends, _ = harness
    with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
        session_id = open_attempt(ws, "camera")["session_id"]
        ws.send_json({"type": "stop"})
        assert ws.receive_json()["fatal"] is True
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()
    assert backends[0].closed.wait(2)
    assert client.delete(f"/api/sessions/{session_id}").status_code == 200
