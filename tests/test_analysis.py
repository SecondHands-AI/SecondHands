"""Synthetic-trace tests for angles, rep counters, scorers, and the session analyzer."""

import json
import math
import subprocess
import sys
from pathlib import Path

import pytest

from secondhands.analysis import angles
from secondhands.analysis.reps import (
    SitToStandCounter,
    SitToStandThresholds,
    SquatCounter,
    SquatThresholds,
)
from secondhands.analysis.scorers import ChairStand30, FiveTimesSitToStand, SingleLegStance
from secondhands.analysis.session import SessionAnalyzer
from secondhands.perception.base import COCO_JOINTS, Keypoints

IMAGE = (640, 480)
FPS = 30
FRAME_MS = 1000 / FPS
KEYPOINTS = Path(__file__).resolve().parents[1] / "artifacts" / "keypoints"
# Stands counted in the team 5xSTS recordings at 60 frames per second, and how many
# shallow attempts are tolerated. The second performer stands once more at the end to
# walk off, after the fifth stand has stopped the clock. The RTMPose-s run of the second
# recording on the laptop NPU misses its second stand, whose rise in that signal is only
# about 60 % of the first stand's height, and reports it as a shallow attempt instead.
RECORDINGS = {"recording-1": (5, 0), "recording-2": (6, 0), "recording-2-rtmpose-npu": (5, 1)}


def frontal_pose(drop: float, confidence: float = 0.9, lean_x: float = 0.0) -> Keypoints:
    """A person facing the camera: torso length 0.2, knees `drop` torso lengths below hips."""
    aspect = IMAGE[0] / IMAGE[1]
    joints = {name: (0.5, 0.2, confidence) for name in COCO_JOINTS}
    joints["left_shoulder"] = (0.45 + lean_x / aspect, 0.3, confidence)
    joints["right_shoulder"] = (0.55 + lean_x / aspect, 0.3, confidence)
    joints["left_hip"] = (0.46, 0.5, confidence)
    joints["right_hip"] = (0.54, 0.5, confidence)
    knee_y = 0.5 + drop * 0.2
    joints["left_knee"] = (0.45, knee_y, confidence)
    joints["right_knee"] = (0.55, knee_y, confidence)
    joints["left_ankle"] = (0.45, min(knee_y + 0.2, 1.0), confidence)
    joints["right_ankle"] = (0.55, min(knee_y + 0.2, 1.0), confidence)
    return Keypoints(
        tuple(joints[name] for name in COCO_JOINTS), IMAGE, 5.0, "test", "synthetic", 0.95
    )


def ramp(start: float, end: float, seconds: float):
    frames = max(int(round(seconds * FPS)), 1)
    return [start + (end - start) * (i + 1) / frames for i in range(frames)]


def sts_signal(reps=1, seated=0.3, standing=1.1, rise_s=1.0, hold_s=0.5, sit_s=1.0, rest_s=0.5):
    """Leg-drop values per frame: rest seated, rise, hold standing, sit, rest."""
    values = [seated] * int(rest_s * FPS)
    for _ in range(reps):
        values += ramp(seated, standing, rise_s)
        values += [standing] * int(hold_s * FPS)
        values += ramp(standing, seated, sit_s)
        values += [seated] * int(rest_s * FPS)
    return values


def fast_trace(
    fps, reps=5, seated=0.3, standing=1.1, rise_s=0.3, hold_s=0.4, sit_s=0.4, rest_s=0.5
):
    """`(t_ms, leg_drop)` samples at `fps` for a performer as quick as the team recordings."""

    def ramp(start, end, seconds):
        frames = max(int(round(seconds * fps)), 1)
        return [start + (end - start) * (i + 1) / frames for i in range(frames)]

    values = [seated] * int(rest_s * fps)
    for _ in range(reps):
        values += ramp(seated, standing, rise_s) + [standing] * int(hold_s * fps)
        values += ramp(standing, seated, sit_s) + [seated] * int(rest_s * fps)
    return [(index * 1000 / fps, value) for index, value in enumerate(values)]


def run_trace(trace, protocol="5xsts", references=(0.3, 1.1)):
    analyzer = SessionAnalyzer(protocol, "s-test")
    analyzer.set_references(*references)
    for t_ms, drop in trace:
        analyzer.push(frontal_pose(drop), t_ms)
    return analyzer


def run_session(values, protocol="cs-30", smoothing_ms=0.0, confidence=0.9, references=None):
    """Feed a leg-drop trace; `None` entries are frames without a person."""
    analyzer = SessionAnalyzer(protocol, "s-test", smoothing_ms=smoothing_ms)
    if references is not None:
        analyzer.set_references(*references)
    for index, drop in enumerate(values):
        pose = None if drop is None else frontal_pose(drop, confidence)
        analyzer.push(pose, index * FRAME_MS)
    return analyzer


def plateau_start(values, predicate, after=0):
    """First frame where the value satisfies `predicate` and has stopped changing."""
    return next(
        i for i, v in enumerate(values) if i > after and predicate(v) and v == values[i - 1]
    )


def test_joint_angle_and_pose_features():
    assert angles.joint_angle((0, 1), (0, 0), (1, 0)) == pytest.approx(90)
    assert angles.joint_angle((0, -1), (0, 0), (0, 1)) == pytest.approx(180)
    assert angles.joint_angle((0, 0), (0, 0), (1, 0)) is None
    pose = frontal_pose(1.0)
    assert angles.leg_drop(pose) == pytest.approx(1.0)
    assert angles.trunk_lean(pose) == pytest.approx(0.0)
    assert angles.trunk_lean(frontal_pose(1.0, lean_x=0.2)) == pytest.approx(45.0)
    left, right = angles.knee_angles(pose)
    assert left == pytest.approx(180, abs=5) and right == pytest.approx(180, abs=5)
    assert angles.symmetry(100, 80) == pytest.approx(20)
    assert angles.symmetry(None, 80) is None
    assert angles.hip_height(pose, seated_y=0.6, standing_y=0.4) == pytest.approx(0.5)


def test_low_confidence_joints_return_none_and_never_raise():
    pose = frontal_pose(1.0, confidence=0.1)
    assert angles.leg_drop(pose) is None
    assert angles.trunk_lean(pose) is None
    assert angles.knee_angles(pose) == (None, None)
    sample = angles.features(pose)
    assert sample["leg_drop"] is None and sample["visible"] == 0
    for value in sample.values():
        assert value is None or not (isinstance(value, float) and math.isnan(value))
    counter = SitToStandCounter("s")
    assert counter.step(sample, 0) == []
    assert counter.step(angles.features(None), 33) == []
    analyzer = SessionAnalyzer("5xsts")
    analyzer.push(None, 0)
    analyzer.push(pose, 33)
    assert analyzer.summary()["reps"] == 0 and analyzer.summary()["quality"] == "invalid"


def test_smoothing_removes_a_one_frame_glitch():
    median = angles.MedianOfThree()
    values = [median.update(v) for v in [0.3, 0.3, 1.2, 0.3, 0.3]]
    assert max(values) == 0.3
    smoother = angles.ExponentialSmoother(120)
    smoothed = [smoother.update(v, i * FRAME_MS) for i, v in enumerate([0.3, 0.3, 1.2, 0.3])]
    assert smoothed[2] < 0.6
    assert smoother.update(None, 200) == smoothed[-1]
    # Below about 20 frames per second the median window would delay a 250 ms rise by most
    # of its length, so samples more than 50 ms apart pass through unchanged.
    sparse = angles.MedianOfThree()
    assert [sparse.update(v, i * 100) for i, v in enumerate([0.3, 0.3, 1.2, 0.3])][2] == 1.2
    dense = angles.MedianOfThree()
    assert [dense.update(v, i * 33) for i, v in enumerate([0.3, 0.3, 1.2, 0.3])][2] == 0.3
    glitched = [0.3] * 15 + [1.2] + [0.3] * 15
    assert run_session(glitched).summary()["reps"] == 0
    assert all(
        event["type"] != "phase" or event["phase"] == "seated"
        for event in run_session(glitched).events
    )


def test_slope_spans_the_same_wall_clock_time_at_any_frame_rate():
    for fps in (60, 30, 10):
        slope = angles.Slope(50)
        values = [slope.update(0.1 * i / fps, i * 1000 / fps) for i in range(12)]
        assert values[0] == 0.0 and values[-1] == pytest.approx(0.1)
    slope = angles.Slope(50)
    slope.update(0.0, 0)
    assert slope.update(1.0, 100) == pytest.approx(10.0)
    assert slope.update(1.0, 100) == 0.0


def test_one_clean_sit_to_stand_counts_one_rep_with_plausible_timing():
    counter = SitToStandCounter("s-1", SitToStandThresholds(min_phase_ms=100))
    values = sts_signal(reps=1, rise_s=1.0, hold_s=0.5, sit_s=1.0)
    events = []
    for index, drop in enumerate(values):
        events += counter.step({"leg_drop": drop, "core_confidence": 0.9}, index * FRAME_MS)
    reps = [event for event in events if event["type"] == "rep_event"]
    assert len(reps) == 1
    rep = reps[0]
    # Seat-off is the first frame above the seated threshold, the stand is confirmed once
    # the rise has stopped, and the return to the seat is the first frame back below the
    # seated threshold: crossings, so a low frame rate cannot miss a short phase.
    expected_rise_start = next(i for i, v in enumerate(values) if v > 0.5) * FRAME_MS
    expected_stand = (
        plateau_start(values, lambda v: v > counter.thresholds.standing_drop) * FRAME_MS
    )
    expected_seated = next(i for i, v in enumerate(values) if i > 40 and v < 0.5) * FRAME_MS
    assert abs(rep["rise_start_ms"] - expected_rise_start) <= FRAME_MS + 1e-6
    assert abs(rep["stand_ms"] - expected_stand) <= FRAME_MS + 1e-6
    assert abs(rep["seated_ms"] - expected_seated) <= FRAME_MS + 1e-6
    assert abs(rep["rise_ms"] - (expected_stand - expected_rise_start)) <= 2 * FRAME_MS
    standing = counter.thresholds.standing_drop
    expected_sit_start = next(i for i, v in enumerate(values) if i > 40 and v < standing) * FRAME_MS
    assert abs(rep["sit_ms"] - (expected_seated - expected_sit_start)) <= 2 * FRAME_MS
    stands = [event for event in events if event["type"] == "stand"]
    assert len(stands) == 1 and stands[0]["t_ms"] == rep["stand_ms"]
    assert stands[0]["rise_ms"] == rep["rise_ms"] and stands[0]["rep"] == 1
    assert rep["duration_ms"] == rep["seated_ms"] - rep["rise_start_ms"]
    assert rep["source"] == "rules" and rep["phase"] == "seated" and rep["flags"] == []
    assert rep["depth_score"] == 1.0 and rep["quality"]["status"] == "pass"
    assert [e["phase"] for e in events if e["type"] == "phase"] == [
        "seated",
        "rising",
        "standing",
        "sitting",
        "seated",
    ]


def test_session_counts_exactly_n_reps_through_smoothing():
    for n in (1, 3, 5):
        analyzer = run_session(sts_signal(reps=n), protocol="5xsts", smoothing_ms=120)
        summary = analyzer.summary()
        assert summary["reps"] == n and summary["cycles"] == n, n
        assert summary["shallow_attempts"] == 0
        assert summary["type"] == "session_summary" and summary["exercise"] == "chair_stand"
        rep = analyzer.reps[0]
        crossing = next(i for i, v in enumerate(sts_signal(reps=n)) if v > 0.55) * FRAME_MS
        # The exponential smoother lags by about its time constant, never leads.
        assert crossing - FRAME_MS <= rep["rise_start_ms"] <= crossing + 120 + 2 * FRAME_MS
    score = analyzer.summary()["score"]
    assert score["protocol"] == "5xsts" and score["complete"] and not score["above_threshold"]
    assert score["total_s"] == pytest.approx(
        (analyzer.reps[4]["stand_ms"] - analyzer.reps[0]["rise_start_ms"]) / 1000, abs=0.006
    )
    assert len(score["transitions"]) == 5


@pytest.mark.parametrize("every", [2, 3, 4, 5, 6])
def test_subsampled_60_fps_trace_counts_every_rep_with_timing_within_one_frame(every):
    """Every 2nd to 6th frame of a 60 fps trace is 30 down to 10 frames per second."""
    full = fast_trace(60)
    reference = run_trace(full)
    assert reference.summary()["reps"] == 5
    subsampled = run_trace(full[::every])
    summary = subsampled.summary()
    assert summary["reps"] == 5 and summary["cycles"] == 5 and summary["shallow_attempts"] == 0
    interval_ms = 1000 / 60 * every
    for full_stand, stand in zip(reference.stands, subsampled.stands, strict=True):
        assert abs(full_stand["t_ms"] - stand["t_ms"]) <= interval_ms + 1, stand["rep"]
    for full_rep, rep in zip(reference.reps, subsampled.reps, strict=True):
        for key in ("rise_start_ms", "stand_ms", "sit_start_ms", "seated_ms"):
            assert abs(full_rep[key] - rep[key]) <= interval_ms + 1, (rep["rep"], key)
    total = summary["score"]["total_s"]
    # The total spans two independently timed events, so allow one interval for each.
    expected_total = reference.summary()["score"]["total_s"]
    assert total == pytest.approx(expected_total, abs=2 * interval_ms / 1000)


@pytest.mark.skipif(
    not all((KEYPOINTS / f"{name}.jsonl").is_file() for name in RECORDINGS),
    reason="team recording keypoints are not in artifacts/keypoints",
)
@pytest.mark.parametrize("name", sorted(RECORDINGS))
def test_team_recordings_count_the_same_stands_from_60_down_to_10_fps(name):
    from secondhands.analysis.__main__ import iter_jsonl

    reference = None
    for every in (1, 2, 3, 4, 5, 6):
        analyzer = SessionAnalyzer("5xsts", name)
        for t_ms, keypoints in iter_jsonl(KEYPOINTS / f"{name}.jsonl", every):
            analyzer.push(keypoints, t_ms)
        summary = analyzer.summary()
        reference = summary if reference is None else reference
        stands, shallow = RECORDINGS[name]
        assert summary["reps"] == stands and summary["shallow_attempts"] <= shallow, every
        assert summary["score"]["complete"] and summary["score"]["reps"] == 5, every
        assert summary["score"]["total_s"] == pytest.approx(
            reference["score"]["total_s"], abs=0.3
        ), every


def test_shallow_rise_is_reported_and_not_counted():
    shallow_top = 0.3 + 0.6 * (1.1 - 0.3)  # 60 % of the way to standing
    values = (
        [0.3] * 15
        + ramp(0.3, shallow_top, 0.8)
        + [shallow_top] * 10
        + ramp(shallow_top, 0.3, 0.8)
        + [0.3] * 15
    )
    analyzer = run_session(values, references=(0.3, 1.1))
    summary = analyzer.summary()
    assert summary["reps"] == 0 and summary["shallow_attempts"] == 1
    attempt = next(e for e in analyzer.events if e["type"] == "shallow_attempt")
    # `reached` is in calibrated units: 0 at the seated reference, 1 at the standing one.
    assert attempt["reached"] == pytest.approx(0.6, abs=0.02) and attempt["cues"]


def test_slow_rise_sets_the_flag_and_cue():
    # Quick off the seat, then a long stall through the hard middle of the rise.
    slow = [0.3] * 15 + ramp(0.3, 0.6, 0.5) + ramp(0.6, 0.85, 7.0) + ramp(0.85, 1.1, 0.3)
    slow += [1.1] * 15 + ramp(1.1, 0.3, 1.0) + [0.3] * 15
    analyzer = run_session(slow, references=(0.3, 1.1))
    rep = analyzer.reps[0]
    assert "slow_rise" in rep["flags"] and rep["rise_ms"] > 2000
    assert analyzer.summary()["flags"] == ["slow_rise"]
    assert analyzer.summary()["score"]["slow_rises"] == 1


def test_short_gap_mid_rise_still_counts_one_rep():
    values = sts_signal(reps=1, rise_s=1.0)
    mid_rise = next(i for i, v in enumerate(values) if v > 0.9)
    hole = [None] * int(0.5 * FPS)
    with_hole = values[:mid_rise] + hole + values[mid_rise + len(hole) :]
    analyzer = run_session(with_hole, references=(0.3, 1.1))
    summary = analyzer.summary()
    assert summary["reps"] == 1 and summary["shallow_attempts"] == 0
    rep = analyzer.reps[0]
    assert rep["quality"]["status"] == "pass" and rep["cues"] == []
    assert rep["quality"]["longest_gap_ms"] == pytest.approx(500, abs=2 * FRAME_MS)


def test_long_gap_inside_a_rep_marks_it_for_review_without_an_extra_rep():
    values = sts_signal(reps=1, hold_s=0.5)
    stand = next(i for i, v in enumerate(values) if v >= 1.1)
    with_hole = values[: stand + 5] + [None] * int(2.0 * FPS) + values[stand + 5 :]
    analyzer = run_session(with_hole, references=(0.3, 1.1))
    summary = analyzer.summary()
    assert summary["reps"] == 1 and summary["shallow_attempts"] == 0
    rep = analyzer.reps[0]
    assert rep["quality"]["status"] == "review" and "tracking_review" in rep["flags"]
    assert any(cue.startswith("Tracking lost 2.0 s during rep 1") for cue in rep["cues"])
    assert summary["quality"] == "review"
    # A gap alone never makes a rep: seated, hole, seated.
    quiet = [0.3] * 15 + [None] * int(2.0 * FPS) + [0.3] * 15
    assert run_session(quiet, references=(0.3, 1.1)).summary()["reps"] == 0


def test_tracking_quality_marks_review_or_invalid():
    counter = SitToStandCounter("s")
    values = sts_signal(reps=1)
    for index, drop in enumerate(values):
        confidence = 0.9 if index % 3 else 0.2
        counter.step({"leg_drop": drop, "core_confidence": confidence}, index * FRAME_MS)
    rep = counter.events[-1]
    assert rep["type"] == "rep_event" and rep["quality"]["status"] == "review"
    assert "tracking_review" in rep["flags"]


def test_squat_counter_counts_full_depth_and_flags_shallow():
    counter = SquatCounter("s", SquatThresholds(min_phase_ms=0))
    knees = [175] * 5 + ramp(175, 95, 1.0) + [95] * 5 + ramp(95, 175, 1.0) + [175] * 5
    knees += ramp(175, 130, 1.0) + ramp(130, 175, 1.0) + [175] * 5
    events = []
    for index, knee in enumerate(knees):
        events += counter.step({"knee": knee, "core_confidence": 0.9}, index * FRAME_MS)
    reps = [e for e in events if e["type"] == "rep_event"]
    assert len(reps) == 1 and reps[0]["phase"] == "up" and reps[0]["depth_score"] == 1.0
    shallow = [e for e in events if e["type"] == "shallow_attempt"]
    assert len(shallow) == 1 and shallow[0]["unit"] == "knee_deg"


def _stand(n, start, rise=800):
    return {
        "type": "stand",
        "rep": n,
        "t_ms": start + rise,
        "rise_start_ms": start,
        "rise_ms": rise,
        "flags": ["slow_rise"] if rise > 2000 else [],
    }


def _rep(n, start, rise=800, hold=400, sit=900, flags=()):
    stand = start + rise
    sit_start = stand + hold
    seated = sit_start + sit
    return {
        "type": "rep_event",
        "rep": n,
        "rise_start_ms": start,
        "stand_ms": stand,
        "sit_start_ms": sit_start,
        "seated_ms": seated,
        "rise_ms": rise,
        "sit_ms": sit,
        "duration_ms": seated - start,
        "depth_score": 1.0,
        "flags": list(flags),
        "quality": {"status": "pass"},
    }


def _cycle_events(n, period_ms, rise=800):
    events = []
    for i in range(n):
        events += [_stand(i + 1, i * period_ms, rise), _rep(i + 1, i * period_ms, rise)]
    return events


def test_scorers_match_hand_computed_values():
    events = _cycle_events(12, 3000)
    cs30 = ChairStand30().score(events, start_ms=0)
    # Stand k is reached at 3000 * (k - 1) + 800 ms; k = 10 at 27800, k = 11 at 30800.
    assert cs30["reps"] == 10 and cs30["median_rise_ms"] == 800 and cs30["slow_rises"] == 0
    five = FiveTimesSitToStand().score(events)
    assert five["total_s"] == pytest.approx((4 * 3000 + 800) / 1000)
    assert five["complete"] and not five["above_threshold"] and five["quality"] == "pass"
    assert five["transitions"][4] == {"rep": 5, "sit_to_stand_ms": 800, "stand_to_sit_ms": 900}
    slow = FiveTimesSitToStand().score(_cycle_events(5, 4000, rise=2500))
    assert slow["total_s"] == pytest.approx(18.5) and "above_threshold" in slow["flags"]
    assert "slow_rise" in slow["flags"]
    assert FiveTimesSitToStand().score(events[:6])["quality"] == "invalid"
    # The fifth stand completes the test even when the clip ends before the fifth sit.
    ending = _cycle_events(4, 3000) + [_stand(5, 12000)]
    final = FiveTimesSitToStand().score(ending)
    assert final["complete"] and final["reps"] == 5 and final["total_s"] == 12.8
    assert final["transitions"][4]["stand_to_sit_ms"] is None
    samples = [(t * 100, t >= 25, 0.5 + 0.01 * (t % 2), 0.5) for t in range(40)]
    sls = SingleLegStance().score(samples)
    assert sls["hold_s"] == 2.5 and "foot_down" in sls["flags"]
    assert sls["sway_amplitude"] == pytest.approx(0.01)
    assert SingleLegStance(cm_per_unit=100).score(samples)["sway_amplitude"] == pytest.approx(1.0)


def test_replay_cli_reads_jsonl_and_prints_summary(tmp_path):
    path = tmp_path / "trace.jsonl"
    with path.open("w") as handle:
        for index, drop in enumerate(sts_signal(reps=5)):
            record = {"frame_id": index, "captured_ms": round(index * FRAME_MS)}
            record.update(frontal_pose(drop).to_dict())
            handle.write(json.dumps(record) + "\n")
    result = subprocess.run(
        [sys.executable, "-m", "secondhands.analysis", "replay", str(path), "--protocol", "5xsts"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    lines = result.stdout.splitlines()
    summary = json.loads(lines[-1])
    assert summary["type"] == "session_summary" and summary["reps"] == 5
    assert sum(1 for line in lines if '"rep_event"' in line) == 5
    assert sum(1 for line in lines if '"stand"' in line) == 5
    assert summary["score"]["total_s"] > 0
    # `--every 2` keeps every second frame: the same five stands at 15 frames per second.
    result = subprocess.run(
        [sys.executable, "-m", "secondhands.analysis", "replay", str(path)]
        + ["--protocol", "5xsts", "--every", "2", "--summary-only"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    halved = json.loads(result.stdout.splitlines()[-1])
    assert halved["reps"] == 5 and halved["frames"] == (summary["frames"] + 1) // 2
    assert halved["score"]["total_s"] == pytest.approx(summary["score"]["total_s"], abs=0.07)
