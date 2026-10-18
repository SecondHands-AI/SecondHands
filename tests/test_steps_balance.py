"""Synthetic-trace tests for the two-minute step test and the balance holds (SH-T-092).

Traces are built from a standing frontal pose (torso 0.2, knees one torso length below
the hips, ankles together) with one knee lifted by a fraction of the hip-to-knee drop or
one ankle displaced sideways in torso lengths, at 30 frames per second.
"""

import json
import subprocess
import sys

import pytest

from secondhands.analysis.balance import BalanceHoldTimer, BalanceThresholds
from secondhands.analysis.scorers import BalanceHold, TwoMinuteStep, step_reference_band
from secondhands.analysis.session import PROTOCOLS, SessionAnalyzer
from secondhands.analysis.steps import StepTestCounter, StepTestThresholds, limb_features
from secondhands.perception.base import COCO_JOINTS, Keypoints

IMAGE = (640, 480)
ASPECT = IMAGE[0] / IMAGE[1]
FPS = 30
FRAME_MS = 1000 / FPS
TORSO = 0.2  # normalized y; one torso length is 0.2 / ASPECT in normalized x


def limb_pose(
    right_lift=0.0, left_lift=0.0, right_dx=0.0, left_dx=0.0, confidence=0.9
) -> Keypoints:
    """Standing, feet together. `*_lift` raises a knee by that fraction of the hip-to-knee
    drop (the ankle follows); `*_dx` moves an ankle sideways by that many torso lengths."""
    joints = {name: (0.5, 0.2, confidence) for name in COCO_JOINTS}
    joints["left_shoulder"] = (0.45, 0.3, confidence)
    joints["right_shoulder"] = (0.55, 0.3, confidence)
    joints["left_hip"] = (0.46, 0.5, confidence)
    joints["right_hip"] = (0.54, 0.5, confidence)
    for side, lift, dx, x in (
        ("left", left_lift, left_dx, 0.47),
        ("right", right_lift, right_dx, 0.53),
    ):
        knee_y = 0.5 + TORSO * (1 - lift)
        ankle_y = knee_y + TORSO * (1 - lift)
        sign = -1 if side == "left" else 1
        ankle_x = x + sign * dx * TORSO / ASPECT
        joints[f"{side}_knee"] = (x, knee_y, confidence)
        joints[f"{side}_ankle"] = (min(max(ankle_x, 0.0), 1.0), min(ankle_y, 1.0), confidence)
    return Keypoints(
        tuple(joints[name] for name in COCO_JOINTS), IMAGE, 5.0, "test", "synthetic", 0.95
    )


def frames(seconds: float) -> int:
    return int(round(seconds * FPS))


def hold(seconds: float, **pose) -> list[dict]:
    return [dict(pose)] * frames(seconds)


def lift(side: str, peak: float, up_s=0.3, hold_s=0.2, down_s=0.3, rest_s=0.3) -> list[dict]:
    """One knee raise: ramp up, hold, ramp down, rest, as per-frame pose arguments."""
    key = f"{side}_lift"
    out = [{key: peak * (i + 1) / frames(up_s)} for i in range(frames(up_s))]
    out += [{key: peak}] * frames(hold_s)
    out += [{key: peak * (1 - (i + 1) / frames(down_s))} for i in range(frames(down_s))]
    out += [{}] * frames(rest_s)
    return out


def run(trace, protocol="step-2min", before=None):
    """Feed per-frame pose arguments (`None` = no person) through a session."""
    analyzer = SessionAnalyzer(protocol, "s-test")
    if before is not None:
        before(analyzer)
    for index, pose in enumerate(trace):
        analyzer.push(None if pose is None else limb_pose(**pose), index * FRAME_MS)
    return analyzer


def of_type(analyzer, kind):
    return [e for e in analyzer.events if e["type"] == kind]


CALIBRATION = hold(0.5)  # 15 standing frames calibrate the knee and ankle references


def test_limb_features_from_a_standing_pose():
    sample = limb_features(limb_pose())
    assert sample["knee_drop_right"] == pytest.approx(1.0)
    assert sample["knee_drop_left"] == pytest.approx(1.0)
    assert sample["hip_width"] == pytest.approx(0.08 * ASPECT / TORSO)
    assert sample["ankle_sep"] == pytest.approx(0.06 * ASPECT / TORSO)
    assert sample["limb_confidence"] == 0.9
    lifted = limb_features(limb_pose(right_lift=0.5))
    assert lifted["knee_drop_right"] == pytest.approx(0.5)
    assert lifted["knee_drop_left"] == pytest.approx(1.0)
    moved = limb_features(limb_pose(left_dx=0.5))
    assert moved["ankle_dx_left"] - sample["ankle_dx_left"] == pytest.approx(-0.5)
    empty = limb_features(None)
    assert empty["knee_drop_right"] is None and empty["ankle_sep"] is None
    low = limb_features(limb_pose(confidence=0.2))
    assert low["knee_drop_right"] is None and low["hip_width"] is None


def test_step_counter_counts_right_raises_that_reach_the_target():
    # Protocol: knee to the midpoint between knee and hip (target_lift 0.5); only right
    # raises score; a lift that stops short is a shallow attempt; left is tracked.
    trace = CALIBRATION + lift("right", 0.7) + lift("left", 0.7) + lift("right", 0.3)
    trace += lift("right", 0.55) + hold(0.5)
    analyzer = run(trace)
    calibration = of_type(analyzer, "calibration")
    assert len(calibration) == 1 and calibration[0]["knee_drop_ref"]["right"] == pytest.approx(1.0)
    steps = of_type(analyzer, "step")
    assert [(s["side"], s["counted"]) for s in steps] == [
        ("right", True),
        ("left", False),
        ("right", True),
    ]
    assert [s["rep"] for s in steps] == [1, 1, 2]
    assert all("no_alternation" not in s["flags"] for s in steps)
    shallow = of_type(analyzer, "shallow_attempt")
    assert len(shallow) == 1 and shallow[0]["unit"] == "knee_lift"
    assert shallow[0]["reached"] == pytest.approx(0.3, abs=0.02)
    reps = of_type(analyzer, "rep_event")
    assert len(reps) == 3 and reps[0]["side"] == "right" and reps[0]["counted"]
    assert reps[0]["up_ms"] > reps[0]["lift_start_ms"] and reps[0]["down_ms"] > reps[0]["up_ms"]
    assert reps[0]["duration_ms"] == reps[0]["down_ms"] - reps[0]["lift_start_ms"]
    assert reps[0]["quality"]["status"] == "pass" and reps[0]["depth_score"] == 1.0
    # The clock started at the first lift because no cue was given.
    assert analyzer.counter.start_ms == pytest.approx(reps[0]["lift_start_ms"], abs=FRAME_MS)
    summary = analyzer.summary()
    assert summary["reps"] == 2 and summary["steps"] == 2 and summary["left_steps"] == 1
    assert summary["status"] == "stopped_early" and summary["complete"] is False
    assert summary["shallow_attempts"] == 1 and summary["quality"] == "pass"
    assert summary["score"]["protocol"] == "step-2min"
    assert summary["score"]["reference"]["comparison"] == "reference_not_applicable"
    assert "incomplete" in summary["score"]["flags"]


def test_step_counter_flags_right_raises_without_a_left_in_between():
    trace = CALIBRATION + lift("right", 0.7) + lift("right", 0.7) + lift("left", 0.7)
    analyzer = run(trace + hold(0.3))
    steps = of_type(analyzer, "step")
    assert [s["flags"] for s in steps] == [[], ["no_alternation"], []]
    assert analyzer.summary()["steps"] == 2  # alternation failures are flagged, not rejected
    assert "no_alternation" in analyzer.summary()["flags"]


def test_two_minute_window_ends_the_count_and_rests_are_allowed():
    # A 10-second window stands in for the 120 s clock: the rules are the same.
    thresholds = StepTestThresholds(window_s=10.0, rest_ms=2000)
    protocol = PROTOCOLS["step-2min"].__class__(
        "step-2min", "step_test", "step", step=thresholds, window_s=10.0
    )
    trace = CALIBRATION
    for _ in range(7):
        trace = trace + lift("right", 0.7) + lift("left", 0.7)
    analyzer = SessionAnalyzer(protocol, "s-test")
    analyzer.counter.start(500)  # the "Go" cue at the end of calibration
    for index, pose in enumerate(trace):
        analyzer.push(limb_pose(**pose), index * FRAME_MS)
    steps = of_type(analyzer, "step")
    end_ms = analyzer.counter.end_ms
    assert end_ms == 10500
    in_window = [s for s in steps if s["side"] == "right" and s["t_ms"] <= end_ms]
    late = [s for s in steps if s["t_ms"] > end_ms]
    assert late and all("after_window" in s["flags"] and not s["counted"] for s in late)
    assert len(in_window) == 5 and all(s["counted"] for s in in_window)
    phases = [e["phase"] for e in of_type(analyzer, "phase")]
    assert phases[0] == "ready" and "done" in phases and "resting" not in phases
    done = next(e for e in of_type(analyzer, "phase") if e["phase"] == "done")
    assert done["t_ms"] == 10500
    summary = analyzer.summary()
    assert summary["steps"] == 5 and summary["complete"] and summary["status"] == "completed"
    assert summary["elapsed_ms"] == 10000 and summary["steps_per_minute"] == 30.0
    assert summary["score"]["steps"] == 5 and summary["score"]["complete"]
    # A rest longer than rest_ms inside the window is counted; the clock keeps going.
    rested = CALIBRATION + lift("right", 0.7) + hold(3.0) + lift("right", 0.7) + hold(0.3)
    analyzer = SessionAnalyzer(protocol, "s-test")
    for index, pose in enumerate(rested):
        analyzer.push(limb_pose(**pose), index * FRAME_MS)
    summary = analyzer.summary()
    assert summary["rests"] == 1 and summary["rest_ms"] >= 2500
    assert "resting" in [e["phase"] for e in of_type(analyzer, "phase")]
    assert summary["status"] == "stopped_early" and summary["steps"] == 2


def test_step_gap_inside_a_raise_marks_it_for_review_and_the_summary_keeps_the_gap():
    raise_frames = lift("right", 0.7, hold_s=2.0)
    gap_start = frames(0.3) + 5
    for i in range(gap_start, gap_start + frames(1.5)):
        raise_frames[i] = None
    analyzer = run(CALIBRATION + raise_frames + hold(0.3))
    reps = of_type(analyzer, "rep_event")
    assert len(reps) == 1 and reps[0]["quality"]["status"] == "review"
    assert "tracking_review" in reps[0]["flags"] and any(
        "Tracking lost" in c for c in reps[0]["cues"]
    )
    summary = analyzer.summary()
    assert summary["max_gap_ms"] >= 1400 and summary["quality"] == "review"


def test_step_counter_with_fixed_references_skips_calibration():
    counter = StepTestCounter("s", StepTestThresholds(min_phase_ms=0))
    counter.set_references(1.0, 1.0)
    events = []
    for index, pose in enumerate(lift("right", 0.8) + hold(0.2)):
        sample = limb_features(limb_pose(**pose))
        sample["core_confidence"] = 0.9
        events += counter.step(sample, index * FRAME_MS)
    assert [e["type"] for e in events][:2] == ["ready", "stepping"] or events[0]["type"] == "phase"
    assert sum(1 for e in events if e["type"] == "step") == 1 and counter.reps == 1
    with pytest.raises(ValueError):
        StepTestThresholds(low_lift=0.6)


def test_side_by_side_hold_ends_at_a_step_with_the_held_time():
    # Feet together from the first frame; a step (the right ankle moves) 6 s after the
    # hold started. Expected: held 6 s, reason `step`, the 10 s target not reached.
    trace = CALIBRATION + hold(6.0) + hold(1.0, right_dx=0.6)
    analyzer = run(trace, "balance-sbs")
    starts = of_type(analyzer, "hold_start")
    assert len(starts) == 1 and starts[0]["side"] == "both" and starts[0]["target_ms"] == 10000
    assert starts[0]["t_ms"] == 500
    ends = of_type(analyzer, "hold_end")
    assert len(ends) == 1
    assert ends[0]["reason"] == "step" and ends[0]["target_reached"] is False
    assert ends[0]["held_ms"] == pytest.approx(6000, abs=FRAME_MS)
    assert ends[0]["status"] == "ended_early" and "step" in ends[0]["flags"]
    phases = [e["phase"] for e in of_type(analyzer, "phase")]
    assert phases == ["ready", "holding", "recover"]
    summary = analyzer.summary()
    assert summary["hold_s"]["both"] == pytest.approx(6.0, abs=0.04)
    assert summary["holds"]["both"]["reason"] == "step" and summary["complete"]
    assert summary["all_targets_reached"] is False and summary["quality"] == "pass"
    assert summary["score"]["protocol"] == "balance-sbs"
    assert summary["score"]["reference"]["classification"] == "reference_not_applicable"
    assert summary["score"]["sides"]["both"]["hold_s"] == pytest.approx(6.0, abs=0.04)


def test_side_by_side_hold_reaches_the_ten_second_target():
    analyzer = run(CALIBRATION + hold(11.0), "balance-sbs")
    ends = of_type(analyzer, "hold_end")
    assert len(ends) == 1 and ends[0]["reason"] == "target" and ends[0]["target_reached"]
    assert ends[0]["held_ms"] == 10000 and ends[0]["t_ms"] == 10500
    assert [e["phase"] for e in of_type(analyzer, "phase")] == ["ready", "holding", "done"]
    summary = analyzer.summary()
    assert summary["hold_s"] == {"both": 10.0} and summary["all_targets_reached"]
    assert summary["holds"]["both"]["status"] == "completed" and summary["reps"] == 1


def test_forward_knee_lift_times_both_sides_and_keeps_the_foot_down_time():
    # Right knee up for 5.5 s (target 5 s reached; foot down kept separately), then the
    # left knee for 2.2 s before it touches down (ended early, not rounded up).
    trace = CALIBRATION + hold(5.5, right_lift=0.4) + hold(1.0) + hold(2.2, left_lift=0.4)
    analyzer = run(trace + hold(1.0), "balance-knee-lift")
    starts = of_type(analyzer, "hold_start")
    assert [(s["side"], s["stance_side"], s["flags"]) for s in starts] == [
        ("right", "left", []),
        ("left", "right", []),
    ]
    ends = of_type(analyzer, "hold_end")
    assert ends[0]["side"] == "right" and ends[0]["reason"] == "target"
    assert ends[0]["held_ms"] == 5000 and ends[0]["t_ms"] == starts[0]["t_ms"] + 5000
    assert ends[1]["side"] == "left" and ends[1]["reason"] == "foot_down"
    assert ends[1]["held_ms"] == pytest.approx(2200, abs=FRAME_MS) and not ends[1]["target_reached"]
    down = of_type(analyzer, "foot_down")
    assert len(down) == 1 and down[0]["side"] == "right"
    assert down[0]["actual_hold_ms"] == pytest.approx(5500, abs=FRAME_MS)
    phases = [e["phase"] for e in of_type(analyzer, "phase")]
    assert phases == [
        "ready_right",
        "holding_right",
        "recover_right",
        "ready_left",
        "holding_left",
        "recover_left",
        "done",
    ]
    summary = analyzer.summary()
    assert summary["hold_s"]["right"] == 5.0 and summary["hold_s"]["left"] == pytest.approx(
        2.2, abs=0.04
    )
    assert summary["holds"]["right"]["status"] == "completed"
    assert summary["holds"]["left"]["status"] == "ended_early"
    assert summary["holds"]["left"]["stance_side"] == "right"
    assert summary["complete"] and not summary["all_targets_reached"]
    assert summary["score"]["sides"]["left"]["reason"] == "foot_down"
    assert summary["score"]["protocol"] == "balance-knee-lift"


def test_forward_knee_lift_records_a_left_first_attempt_with_an_order_flag():
    trace = CALIBRATION + hold(5.5, left_lift=0.4) + hold(1.0) + hold(5.5, right_lift=0.4)
    analyzer = run(trace + hold(0.5), "balance-knee-lift")
    starts = of_type(analyzer, "hold_start")
    assert [(s["side"], s["flags"]) for s in starts] == [("left", ["order"]), ("right", [])]
    phases = [e["phase"] for e in of_type(analyzer, "phase")]
    assert phases[0] == "ready_right" and phases[-1] == "done"
    assert analyzer.summary()["all_targets_reached"]


def test_side_leg_lift_both_sides_and_a_stance_step_ends_the_hold():
    # Right leg out for 5.5 s (target reached). Left leg out, but the right (stance)
    # foot steps after 3 s: the hold ends with reason `step` at 3 s.
    trace = CALIBRATION + hold(5.5, right_dx=0.5) + hold(1.0) + hold(3.0, left_dx=0.5)
    trace += hold(1.0, left_dx=0.5, right_dx=0.5) + hold(1.0)
    analyzer = run(trace, "balance-side-leg")
    ends = of_type(analyzer, "hold_end")
    assert [(e["side"], e["reason"]) for e in ends] == [("right", "target"), ("left", "step")]
    assert ends[0]["held_ms"] == 5000
    assert ends[1]["held_ms"] == pytest.approx(3000, abs=FRAME_MS)
    summary = analyzer.summary()
    assert summary["hold_s"]["right"] == 5.0
    assert summary["hold_s"]["left"] == pytest.approx(3.0, abs=0.04)
    assert summary["variant"] == "side-leg-lift" and summary["complete"]
    assert "step" in summary["flags"]
    # A session that stops while the second side is still held reports the open hold.
    short = CALIBRATION + hold(5.5, right_dx=0.5) + hold(1.0) + hold(2.0, left_dx=0.5)
    open_summary = run(short, "balance-side-leg").summary()
    assert open_summary["holds"]["left"]["reason"] == "session_end"
    assert open_summary["hold_s"]["left"] == pytest.approx(2.0, abs=0.04)
    # Nothing attempted on one side: null, not zero.
    one = run(CALIBRATION + hold(5.5, right_dx=0.5) + hold(1.0), "balance-side-leg").summary()
    assert one["hold_s"] == {"right": 5.0, "left": None}
    assert one["holds"]["left"]["status"] == "not_attempted" and not one["complete"]


def test_balance_gap_marks_the_hold_for_review_and_never_ends_it():
    trace = CALIBRATION + hold(2.0, right_lift=0.4) + [None] * frames(1.5)
    trace += hold(2.0, right_lift=0.4) + hold(1.0)
    analyzer = run(trace, "balance-knee-lift")
    ends = of_type(analyzer, "hold_end")
    assert len(ends) == 1 and ends[0]["reason"] == "target" and ends[0]["held_ms"] == 5000
    assert ends[0]["quality"]["status"] == "review" and "tracking_review" in ends[0]["flags"]
    assert analyzer.summary()["quality"] == "review"
    assert analyzer.summary()["max_gap_ms"] >= 1400


def test_balance_timer_validates_its_inputs():
    with pytest.raises(ValueError):
        BalanceHoldTimer("s", variant="tandem")
    with pytest.raises(ValueError):
        BalanceThresholds(knee_lift=0.05, hysteresis=0.08)
    timer = BalanceHoldTimer("s", BalanceThresholds(min_phase_ms=0), variant="side-by-side")
    timer.set_references(
        knee_drop_right=1.0, knee_drop_left=1.0, ankle_dx_right=0.0, ankle_dx_left=0.0
    )
    assert timer.step({"gap": True, "core_confidence": 0.0}, 0) == []
    assert timer.pending_side() == "both"


def test_step_reference_bands_follow_the_benchmark_examples():
    # BENCHMARKS_AND_EXAMPLE_DATA.md section 4, age 72, female reference group: 68-101.
    band = step_reference_band(72, "female")
    assert band == {"age_band": [70, 74], "group": "female", "p25": 68, "p75": 101}
    scorer = TwoMinuteStep()
    done = {"steps": 84, "complete": True, "status": "completed"}
    assert scorer.score(done, 72, "female")["reference"]["comparison"] == "within_reference_band"
    assert scorer.score({**done, "steps": 50}, 72, "female")["reference"]["comparison"] == (
        "below_reference_band"
    )
    assert scorer.score({**done, "steps": 68}, 72, "female")["reference"]["comparison"] == (
        "within_reference_band"
    )
    assert scorer.score({**done, "steps": 110}, 72, "female")["reference"]["comparison"] == (
        "above_reference_band"
    )
    early = scorer.score({"steps": 40, "complete": False, "elapsed_ms": 70000}, 72, "female")
    assert early["reference"]["comparison"] == "reference_not_applicable"
    assert "incomplete" in early["flags"] and early["elapsed_s"] == 70.0
    deviation = scorer.score(done, 72, "female", protocol_deviation=True)
    assert deviation["reference"]["comparison"] == "reference_not_applicable"
    assert scorer.score(done)["reference"]["comparison"] == "reference_not_applicable"
    assert step_reference_band(59, "male") is None and step_reference_band(95, "female") is None
    assert scorer.score(done)["reference_source"].startswith("RehabMeasures")
    assert len(scorer.score(done)["reference"]["bands"]) == 7
    balance = BalanceHold("forward-knee-lift", 5.0, "balance-knee-lift").score(
        {"holds": {"right": {"held_ms": 4900, "target_reached": False, "status": "ended_early"}}}
    )
    assert (
        balance["sides"]["right"]["hold_s"] == 4.9
        and not balance["sides"]["right"]["target_reached"]
    )
    assert balance["reference"]["classification"] == "reference_not_applicable"
    assert "section 5" in balance["reference_source"]


def test_replay_cli_runs_the_step_test_protocol(tmp_path):
    path = tmp_path / "steps.jsonl"
    trace = CALIBRATION + lift("right", 0.7) + lift("left", 0.7) + lift("right", 0.7) + hold(0.3)
    with path.open("w") as handle:
        for index, pose in enumerate(trace):
            record = {"frame_id": index, "captured_ms": round(index * FRAME_MS)}
            record.update(limb_pose(**pose).to_dict())
            handle.write(json.dumps(record) + "\n")
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "secondhands.analysis",
            "replay",
            str(path),
            "--protocol",
            "step-2min",
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    lines = result.stdout.splitlines()
    summary = json.loads(lines[-1])
    assert summary["protocol"] == "step-2min" and summary["steps"] == 2
    assert sum(1 for line in lines if '"step"' in line) == 3
