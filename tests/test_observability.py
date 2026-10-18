import csv
import io

from test_tracker_api import ORIGIN, collect_until, pose_client, start, sts_signal

from secondhands.analysis.dataset_report import agreement, dataset_report
from secondhands.api.observability import EventLog, Metrics


def run_session(client, **overrides):
    with client.websocket_connect("/api/tracker", headers=ORIGIN) as ws:
        start(ws, **overrides)
        collect_until(ws, lambda m: m["type"] == "stand" and m["rep"] == 5)
        assert client.get("/api/metrics").json()["live"]["frames"] > 0  # live while running
        ws.send_json({"type": "stop"})
        tail = collect_until(ws, lambda m: m["type"] == "stopped")
    return tail[-1]["session_id"]


def test_metrics_logs_and_analysis_after_a_session(tmp_path):
    with pose_client(tmp_path, sts_signal()) as client:
        session_id = run_session(client)
        metrics = client.get("/api/metrics").json()
        assert metrics["busy"] is False and metrics["live"] is None
        assert metrics["counters"]["sessions_started"] == 1
        assert metrics["counters"]["sessions_stored"] == 1
        assert metrics["last_session"]["session_id"] == session_id
        assert metrics["last_session"]["reps"] == 5
        assert metrics["inference_ms"]["p50"] == 7.5  # the fake backend's inference time
        assert metrics["frame_interval_ms"]["fps_median"] > 25

        logs = client.get("/api/logs").json()
        kinds = [event["kind"] for event in logs["events"]]
        assert "session_start" in kinds and "session_stop" in kinds
        stop = next(e for e in logs["events"] if e["kind"] == "session_stop")
        assert stop["session_id"] == session_id and stop["details"]["reps"] == 5
        only_errors = client.get("/api/logs", params={"level": "error"}).json()["events"]
        assert only_errors == []
        assert (tmp_path / "logs").is_dir() and any((tmp_path / "logs").glob("events-*.jsonl"))

        client.post(f"/api/sessions/{session_id}/reference", json={"seconds": 9.0})
        report = client.get("/api/analysis").json()
        assert report["sessions"] == 1
        row = report["protocols"][0]
        assert row["protocol"] == "5xsts" and row["with_reference"] == 1
        assert row["agreement"]["n"] == 1
        assert report["pairs"][0]["reference_ms"] == 9000

        text = client.get("/api/analysis/sessions.csv").text
        rows = list(csv.DictReader(io.StringIO(text)))
        assert rows[0]["session_id"] == session_id and rows[0]["reference_s"] == "9.0"


def test_a_busy_camera_is_counted_and_logged(tmp_path):
    with pose_client(tmp_path, sts_signal()) as client:
        with client.websocket_connect("/api/tracker", headers=ORIGIN) as first:
            start(first)
            with client.websocket_connect("/api/tracker", headers=ORIGIN) as second:
                assert start(second)["status"] == 409
            assert client.get("/api/metrics").json()["busy"] is True
        assert client.get("/api/metrics").json()["counters"]["sessions_rejected_busy"] == 1
        busy = client.get("/api/logs", params={"kind": "camera_busy"}).json()["events"]
        assert busy and busy[0]["level"] == "warning"


def test_record_traces_env_saves_a_trace_for_every_session(tmp_path, monkeypatch):
    monkeypatch.setenv("SECONDHANDS_RECORD_TRACES", "1")
    with pose_client(tmp_path, sts_signal()) as client:
        run_session(client)
        assert list((tmp_path / "traces").glob("*.jsonl"))


def test_agreement_statistics():
    stats = agreement([(10_000, 9_800), (9_000, 9_100), (12_000, 12_000)])
    assert stats["n"] == 3 and stats["bias_ms"] == round((200 - 100 + 0) / 3, 1)
    assert stats["mae_ms"] == 100.0 and stats["within_500ms"] == 1.0
    assert stats["loa_low_ms"] < stats["bias_ms"] < stats["loa_high_ms"]
    assert agreement([]) is None


def test_dataset_report_groups_by_protocol_and_participant():
    records = [
        {
            "id": "a",
            "protocol": "5xsts",
            "participant_label": "P-A",
            "started_at": "2026-10-18T09:00:00",
            "reps": 5,
            "quality": "pass",
            "median_inference_ms": 1.6,
            "reference_ms": 9500,
            "trace_file": "a.jsonl",
            "note": "",
            "summary": {"score": {"total_s": 9.7}, "flags": ["shallow"]},
        },
        {
            "id": "b",
            "protocol": "5xsts",
            "participant_label": "P-B",
            "started_at": "2026-10-18T10:00:00",
            "reps": 4,
            "quality": "review",
            "median_inference_ms": 1.8,
            "reference_ms": None,
            "trace_file": None,
            "note": "chair with arms",
            "summary": {"score": {}, "flags": []},
        },
        {
            "id": "c",
            "protocol": "tug",
            "participant_label": "P-A",
            "started_at": "2026-10-18T10:30:00",
            "reps": 1,
            "quality": "pass",
            "median_inference_ms": 1.7,
            "reference_ms": None,
            "trace_file": None,
            "note": "",
            "summary": {"score": {"total_s": 8.4}},
        },
    ]
    report = dataset_report(records)
    assert report["sessions"] == 3 and report["participants"] == 2
    sts = next(p for p in report["protocols"] if p["protocol"] == "5xsts")
    assert sts["sessions"] == 2 and sts["pass_rate"] == 0.5 and sts["with_trace"] == 1
    assert sts["agreement"]["bias_ms"] == 200.0
    assert report["flags"] == {"shallow": 1}
    assert report["completeness"] == {"with_trace": 1, "with_reference": 1, "with_note": 1}
    assert report["by_participant"][0]["participant_label"] == "P-A"


def test_event_log_filters_and_metrics_snapshot_are_bounded(tmp_path):
    log = EventLog(tmp_path / "logs", capacity=3)
    for i in range(5):
        log.add("info" if i % 2 else "error", "x", f"event {i}", session_id="s")
    events = log.query()
    assert [e["message"] for e in events] == ["event 4", "event 3", "event 2"]
    assert [e["message"] for e in log.query(level="error")] == ["event 4", "event 2"]
    assert log.query(text="event 3")[0]["message"] == "event 3"
    snapshot = Metrics().snapshot(busy=False)
    assert snapshot["live"] is None and snapshot["inference_ms"]["p50"] is None


def test_hardware_feed_is_off_without_a_url_and_reports_samples():
    from secondhands.api.observability import HardwareFeed

    assert HardwareFeed(None).snapshot() is None
    feed = HardwareFeed("ws://127.0.0.1:1/stats")
    feed._samples.extend(
        [
            {"t": 1, "cpu": 20, "mem": 40, "gpu": 1, "npu": 5},
            {"t": 2, "cpu": 25, "mem": 40, "gpu": 2, "npu": 60},
        ]
    )
    snapshot = feed.snapshot()
    assert (
        snapshot["latest"]["npu"] == 60
        and snapshot["npu_peak"] == 60
        and snapshot["connected"] is False
    )


def test_deleting_junk_sessions_removes_rows_and_parks_traces(tmp_path):
    with pose_client(tmp_path, sts_signal()) as client:
        keep = run_session(client)
        junk = run_session(client, record_trace=True)
        trace = next((tmp_path / "traces").glob("*.jsonl")).name
        client.post(f"/api/sessions/{junk}/baseline")
        result = client.post("/api/sessions/delete", json={"ids": [junk, "missing"]}).json()
        assert result == {"deleted": [junk]}
        assert [row["id"] for row in client.get("/api/sessions").json()] == [keep]
        assert client.get(f"/api/sessions/{junk}").status_code == 404
        assert (tmp_path / "traces" / "deleted" / trace).exists()
        assert client.get("/api/analysis").json()["sessions"] == 1
        kinds = [e["kind"] for e in client.get("/api/logs").json()["events"]]
        assert "session_deleted" in kinds
        assert client.post("/api/sessions/delete", json={"ids": []}).status_code == 422


def test_review_decisions_and_trace_replay(tmp_path):
    with pose_client(tmp_path, sts_signal()) as client:
        good = run_session(client, record_trace=True)
        junk = run_session(client)
        assert client.post(
            f"/api/sessions/{good}/review", json={"status": "accepted", "note": "clean run"}
        ).json() == {"ok": True}
        client.post(
            f"/api/sessions/{junk}/review", json={"status": "rejected", "note": "person left frame"}
        )
        rows = {row["id"]: row for row in client.get("/api/sessions").json()}
        assert (
            rows[good]["review_status"] == "accepted"
            and rows[junk]["review_note"] == "person left frame"
        )
        export = client.get(f"/api/sessions/{good}/export").json()
        assert export["review_status"] == "accepted" and export["frames"] > 0

        report = client.get("/api/analysis").json()
        assert report["sessions"] == 1  # the rejected session is excluded
        assert report["review"]["excluded_rejected"] == 1 and report["review"]["accepted"] == 1

        trace = client.get(f"/api/sessions/{good}/trace", params={"max_frames": 50}).json()
        assert 0 < len(trace["frames"]) <= 50 and len(trace["frames"][0]["k"]) == 17
        assert client.get(f"/api/sessions/{junk}/trace").status_code == 404  # no trace saved
        assert (
            client.post(f"/api/sessions/{good}/review", json={"status": "maybe"}).status_code == 422
        )
        assert (
            client.post("/api/sessions/missing/review", json={"status": "accepted"}).status_code
            == 404
        )
        assert "session_reviewed" in [e["kind"] for e in client.get("/api/logs").json()["events"]]
