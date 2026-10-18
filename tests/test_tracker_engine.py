"""Pure engine tests on synthetic keypoint traces; no camera, model, or service."""

import pytest

from secondhands.analysis.engine import EngineError, FiveStandEngine, Sample
from secondhands.perception.replay import figure, smoothstep
from secondhands.protocols import load

STEP = 100


def protocol(**overrides):
    return load("5xsts", overrides or None)


class Trace:
    """Feeds synthetic frames to an engine with a 100 ms step and collects events."""

    def __init__(self, engine):
        self.engine = engine
        self.t = 0
        self.frame_id = 0
        self.events = []
        self.poses = []

    def feed(self, fraction, count=1, keypoints=None):
        pose = None
        for _ in range(count):
            self.t += STEP
            self.frame_id += 1
            points = keypoints if keypoints is not None else figure(fraction)
            pose, events = self.engine.observe(Sample(self.frame_id, self.t, points, 640, 480))
            self.events.extend(events)
            self.poses.append(pose)
        return pose

    def gap(self, count):
        return self.feed(0.0, count, keypoints=[])

    def ramp(self, start, end, duration_ms):
        steps = duration_ms // STEP
        for i in range(1, steps + 1):
            self.feed(start + (end - start) * smoothstep(i / steps))

    def setup_and_start(self):
        self.feed(0.0, 8)
        self.engine.capture_reference("seated", self.t)
        self.feed(1.0, 8)
        self.engine.capture_reference("standing", self.t)
        self.feed(0.0, 8)
        return self.engine.start(self.t)

    def cycle(self, rise_ms=800, stand_ms=500, lower_ms=800, sit_ms=700):
        self.ramp(0.0, 1.0, rise_ms)
        self.feed(1.0, stand_ms // STEP)
        self.ramp(1.0, 0.0, lower_ms)
        self.feed(0.0, sit_ms // STEP)


def stands(events):
    return [e for e in events if e["phase"] == "standing"]


def test_clean_five_stands_complete_with_first_qualifying_timestamp():
    engine = FiveStandEngine(protocol())
    trace = Trace(engine)
    cue = trace.setup_and_start()
    for _ in range(5):
        trace.cycle()
    record = engine.record()
    assert record["outcome"] == "COMPLETE"
    assert record["reps"] == 5 and record["cycles"] == 4
    assert [e["rep"] for e in stands(trace.events)] == [1, 2, 3, 4, 5]
    assert all(e["source"] == "rules" and e["exercise"] == "5xsts" for e in trace.events)
    # The standing event time is the first frame at or above stand_enter, not the confirmed frame.
    first = stands(trace.events)[0]
    rel = [p["features"]["relative_hip_height"] for p in trace.poses]
    first_qualifying = next(
        p["captured_ms"]
        for p, r in zip(trace.poses, rel, strict=True)
        if r is not None and r >= 0.8
    )
    assert first["t_ms"] == first_qualifying - cue
    assert record["completion_ms"] == stands(trace.events)[-1]["t_ms"]
    assert record["elapsed_ms"] == record["completion_ms"] + engine.t["confirm_ms"]
    assert record["median_rep_ms"] == 2800
    assert record["quality"] == {"valid": True, "reasons": []}
    assert engine.state == "ended"


def test_confirmation_needs_sustained_frames_but_keeps_onset_time():
    engine = FiveStandEngine(protocol(confirm_ms=300))
    trace = Trace(engine)
    trace.setup_and_start()
    trace.ramp(0.0, 1.0, 800)
    onset = next(
        p["captured_ms"] for p in trace.poses if (p["features"]["relative_hip_height"] or 0) >= 0.8
    )
    assert not trace.events
    trace.feed(1.0, 3)
    assert len(stands(trace.events)) == 1
    assert stands(trace.events)[0]["t_ms"] == onset - engine.cue_ms


def test_standing_dwell_and_bounce_do_not_double_count():
    engine = FiveStandEngine(protocol())
    trace = Trace(engine)
    trace.setup_and_start()
    trace.ramp(0.0, 1.0, 800)
    trace.feed(1.0, 30)  # long dwell while standing
    trace.ramp(1.0, 0.5, 300)  # dips below stand_exit without reaching the chair
    trace.ramp(0.5, 1.0, 300)
    trace.feed(1.0, 5)
    assert len(stands(trace.events)) == 1
    assert engine.phase == "standing"
    trace.ramp(1.0, 0.0, 800)
    trace.feed(0.0, 5)
    assert engine.cycles == 1


def test_partial_rise_is_observed_and_not_counted():
    engine = FiveStandEngine(protocol())
    trace = Trace(engine)
    trace.setup_and_start()
    trace.ramp(0.0, 0.6, 500)
    trace.ramp(0.6, 0.0, 500)
    trace.feed(0.0, 3)
    assert engine.reps == 0 and not trace.events
    partial = [o for o in engine.observations if o["code"] == "partial_rise"]
    assert len(partial) == 1 and partial[0]["kind"] == "movement" and partial[0]["rep"] == 1
    trace.cycle()
    assert engine.reps == 1


def test_short_gap_keeps_clock_running_and_completion_precise():
    engine = FiveStandEngine(protocol())
    trace = Trace(engine)
    trace.setup_and_start()
    trace.feed(0.0, 3)
    trace.gap(3)  # 300 ms without a person while seated: under max_gap_ms
    for _ in range(5):
        trace.cycle()
    record = engine.record()
    assert record["outcome"] == "COMPLETE"
    assert record["quality"]["valid"] is True
    assert any(not p["valid"] for p in record["trace"])
    missing = [p for p in record["trace"] if not p["valid"]]
    assert missing[0]["hip_height"] is None and missing[0]["phase"] == "unknown"


def test_gap_crossing_a_stand_invalidates_completion_but_keeps_elapsed():
    engine = FiveStandEngine(protocol())
    trace = Trace(engine)
    trace.setup_and_start()
    for _ in range(4):
        trace.cycle()
    trace.ramp(0.0, 0.5, 300)
    trace.gap(8)  # 800 ms with no person while rising; the person is standing afterwards
    trace.feed(1.0, 5)
    record = engine.record()
    assert record["reps"] == 5
    assert record["outcome"] == "INVALID"
    assert record["completion_ms"] is None
    assert record["elapsed_ms"] > 0
    assert any("crossed" in r for r in record["reasons"])
    assert record["quality"]["valid"] is False
    assert "Gap crossed an endpoint" in record["quality"]["reasons"]
    assert (
        "Timing uncertain: tracking gap crossed this endpoint" in stands(trace.events)[-1]["cues"]
    )


def test_long_gap_invalidates_even_within_the_same_band():
    engine = FiveStandEngine(protocol())
    trace = Trace(engine)
    trace.setup_and_start()
    trace.gap(25)  # 2.5 s could hide a whole cycle
    for _ in range(5):
        trace.cycle()
    record = engine.record()
    assert record["outcome"] == "INVALID" and record["completion_ms"] is None


def test_missing_knees_make_frames_invalid_and_unknown():
    engine = FiveStandEngine(protocol())
    trace = Trace(engine)
    trace.setup_and_start()
    points = figure(1.0)
    points[13][2] = 0.1
    points[14][2] = 0.1
    pose = trace.feed(1.0, keypoints=points)
    assert pose["quality"] == {"valid": False, "reasons": ["knees not tracked"]}
    assert pose["phase"] == "unknown" and pose["features"]["relative_hip_height"] is None
    assert pose["angles"]["left_knee"] is None
    assert engine.reps == 0


def test_time_limit_ends_incomplete():
    engine = FiveStandEngine(protocol(max_attempt_ms=3000))
    trace = Trace(engine)
    trace.setup_and_start()
    trace.feed(0.0, 40)
    record = engine.record()
    assert record["outcome"] == "INCOMPLETE" and record["completion_ms"] is None
    assert record["elapsed_ms"] >= 3000
    assert any(o["code"] == "time_limit" for o in record["observations"])


def test_stop_during_attempt_is_interrupted_with_elapsed():
    engine = FiveStandEngine(protocol())
    trace = Trace(engine)
    cue = trace.setup_and_start()
    trace.cycle()
    trace.cycle()
    engine.end(trace.t + 250, "INTERRUPTED", "Stopped by the operator")
    record = engine.record()
    assert record["outcome"] == "INTERRUPTED" and record["reps"] == 2
    assert record["completion_ms"] is None
    assert record["elapsed_ms"] == trace.t + 250 - cue
    with pytest.raises(EngineError):
        engine.start(trace.t + 300)


def test_stop_during_setup_is_interrupted_with_zero_elapsed():
    engine = FiveStandEngine(protocol())
    engine.end(500, "INTERRUPTED", "Stopped")
    record = engine.record()
    assert record["outcome"] == "INTERRUPTED" and record["elapsed_ms"] == 0
    assert record["cue_ms"] is None and record["events"] == []


def test_references_reject_missing_frames_instability_and_wrong_geometry():
    engine = FiveStandEngine(protocol())
    trace = Trace(engine)
    with pytest.raises(EngineError, match="No frame"):
        engine.capture_reference("seated", 0)
    trace.feed(0.0, 1)
    with pytest.raises(EngineError, match="hold still"):
        engine.capture_reference("seated", trace.t)
    trace.feed(0.0, 1)
    trace.feed(0.3, 1)  # moved
    with pytest.raises(EngineError, match="hold still"):
        engine.capture_reference("seated", trace.t)
    trace.feed(1.0, 8)
    with pytest.raises(EngineError, match="does not look seated"):
        engine.capture_reference("seated", trace.t)
    with pytest.raises(EngineError, match="stale"):
        engine.capture_reference("standing", trace.t + 5000)
    with pytest.raises(EngineError, match="position"):
        engine.capture_reference("kneeling", trace.t)
    trace.feed(0.0, 8)
    with pytest.raises(EngineError, match="full stand"):
        engine.capture_reference("standing", trace.t)
    points = figure(0.0)
    points[13][2] = 0.2
    trace.feed(0.0, 3, keypoints=points)
    with pytest.raises(EngineError, match="left knee"):
        engine.capture_reference("seated", trace.t)


def test_references_must_be_distinct_and_start_needs_seated_pose():
    engine = FiveStandEngine(protocol())
    trace = Trace(engine)
    trace.feed(0.0, 8)
    engine.capture_reference("seated", trace.t)
    trace.feed(0.05, 8)  # barely moved: fails the leg-geometry and separation checks
    with pytest.raises(EngineError, match="Reference rejected"):
        engine.capture_reference("standing", trace.t)
    with pytest.raises(EngineError, match="references first"):
        engine.start(trace.t)
    trace.feed(1.0, 8)
    reference = engine.capture_reference("standing", trace.t)
    assert reference["accepted"] is True and reference["features"]["relative_hip_height"] == 1.0
    assert engine.state == "ready"
    with pytest.raises(EngineError, match="sit down"):
        engine.start(trace.t)
    trace.feed(0.0, 2)
    assert engine.start(trace.t) == trace.t
    assert engine.phase == "seated"


def test_reference_needs_the_full_stability_window_and_resets_after_visibility_loss():
    engine = FiveStandEngine(protocol())
    trace = Trace(engine)
    trace.feed(0.0, 2)
    with pytest.raises(EngineError, match="hold still"):
        engine.capture_reference("seated", trace.t)
    trace.feed(0.0, 6)
    assert engine.capture_reference("seated", trace.t)["accepted"]
    trace.gap(1)
    trace.feed(0.0, 2)
    with pytest.raises(EngineError, match="hold still"):
        engine.capture_reference("seated", trace.t)
    trace.feed(0.0, 6)
    assert engine.capture_reference("seated", trace.t)["accepted"]


def test_inference_that_finishes_after_cue_does_not_trace_a_pre_cue_capture():
    engine = FiveStandEngine(protocol())
    trace = Trace(engine)
    trace.feed(0.0, 8)
    engine.capture_reference("seated", trace.t)
    trace.feed(1.0, 8)
    engine.capture_reference("standing", trace.t)
    trace.feed(0.0, 8)
    engine.start(trace.t + 150)
    pose = trace.feed(0.0)
    assert pose["elapsed_ms"] == 0 and engine.trace == [] and engine.events == []
    pose = trace.feed(0.0)
    assert pose["elapsed_ms"] == 50 and engine.trace[0]["t_ms"] == 50


def test_recapturing_seated_after_standing_recomputes_relative_height():
    engine = FiveStandEngine(protocol())
    trace = Trace(engine)
    trace.feed(0.0, 8)
    engine.capture_reference("seated", trace.t)
    trace.feed(1.0, 8)
    engine.capture_reference("standing", trace.t)
    trace.feed(0.1, 8)
    engine.capture_reference("seated", trace.t)
    assert engine.state == "ready"
    pose = trace.feed(0.1, 1)
    assert pose["features"]["relative_hip_height"] == pytest.approx(0.0, abs=1e-9)


def test_timestamps_must_increase_and_keypoints_are_validated():
    engine = FiveStandEngine(protocol())
    engine.observe(Sample(1, 100, figure(0.0), 640, 480))
    with pytest.raises(EngineError, match="increase"):
        engine.observe(Sample(2, 100, figure(0.0), 640, 480))
    with pytest.raises(ValueError, match="17"):
        engine.observe(Sample(3, 200, figure(0.0)[:5], 640, 480))
    with pytest.raises(ValueError, match="finite"):
        engine.observe(Sample(4, 300, [[float("nan"), 0, 1]] + figure(0.0)[1:], 640, 480))
