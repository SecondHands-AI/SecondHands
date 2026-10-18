"""Synthetic-trace tests for the four-metre gait speed timer and the timed up and go."""

import pytest
from walk_traces import FRAME_MS, frontal_gait_trace, gait_trace, side_pose, tug_trace

from secondhands.analysis.gait import Course, GaitSpeedTimer, GaitThresholds
from secondhands.analysis.session import PROTOCOLS, Protocol, SessionAnalyzer
from secondhands.analysis.tug import TugTimer

FRAME_S = FRAME_MS / 1000


def run(frames, protocol, cue_ms=None, references=None, smoothing_ms=0.0):
    analyzer = SessionAnalyzer(protocol, "s-walk", smoothing_ms=smoothing_ms)
    if references is not None:
        analyzer.set_references(*references)
    cued = False
    for index, pose in enumerate(frames):
        t_ms = index * FRAME_MS
        if cue_ms is not None and not cued and t_ms >= cue_ms:
            analyzer.cue(t_ms)
            cued = True
        analyzer.push(pose, t_ms)
    return analyzer


def events_of(analyzer, kind):
    return [e for e in analyzer.events if e["type"] == kind]


def test_course_validation_and_options():
    course = Course.from_options({"axis": "y", "start": 0.6, "finish": 0.9, "metres": 4})
    assert course == Course("y", 0.6, 0.9, 4.0)
    assert Course.from_options({"start": 0.1}, Course("x", 0.2, 0.8, 3.0)) == Course(
        "x", 0.1, 0.8, 3.0
    )
    with pytest.raises(ValueError):
        Course("z", 0.2, 0.8, 4.0)
    with pytest.raises(ValueError):
        Course("x", 0.5, 0.51, 4.0)
    with pytest.raises(ValueError):
        Course.from_options({"metres": "four"})
    with pytest.raises(ValueError):
        Course.from_options({"lane": 1})


def test_gait_two_trials_time_the_line_crossings_and_select_the_faster():
    analyzer = run(gait_trace(), "gait-4m")
    starts, ends, trials = (events_of(analyzer, k) for k in ("walk_start", "walk_end", "trial"))
    assert [e["trial"] for e in starts] == [1, 2] and [e["trial"] for e in ends] == [1, 2]
    # The leading ankle (x + 0.02) crosses x=0.2 at 0.2 s into the walk and x=0.8 at
    # 4.2 s, so the timed section is 4.0 s; the second walk covers it in 5.2 s.
    assert trials[0]["elapsed_s"] == pytest.approx(4.0, abs=2 * FRAME_S)
    assert trials[0]["speed_m_s"] == pytest.approx(1.0, abs=0.02)
    assert trials[1]["elapsed_s"] == pytest.approx(5.2, abs=2 * FRAME_S)
    assert trials[1]["speed_m_s"] == pytest.approx(0.769, abs=0.02)
    assert starts[0]["t_ms"] == pytest.approx(1000 + 200, abs=2 * FRAME_MS)
    assert all(t["status"] == "completed" and t["quality"]["status"] == "pass" for t in trials)
    phases = [e["phase"] for e in events_of(analyzer, "phase")]
    assert phases == ["ready", "walking", "finished", "ready", "walking", "finished"]
    summary = analyzer.summary()
    score = summary["score"]
    assert summary["protocol"] == "gait-4m" and summary["exercise"] == "gait"
    assert score["complete"] and score["selected_trial"] == 1
    assert score["selected_speed_m_s"] == pytest.approx(1.0, abs=0.02)
    assert score["selected_time_s"] == trials[0]["elapsed_s"]
    assert score["selection_rule"] == "faster_valid_trial"
    assert score["below_reference"] is False and score["reference_speed_m_s"] == 0.8
    assert summary["quality"] == "pass" and summary["flags"] == []


def test_gait_slow_walk_sets_the_reference_flag_and_one_trial_is_review():
    analyzer = run(gait_trace(walk_1_s=10.0, trials=1), "gait-4m")
    score = analyzer.summary()["score"]
    assert score["valid_trials"] == 1 and not score["complete"]
    assert score["selected_speed_m_s"] == pytest.approx(0.5, abs=0.01)
    assert score["below_reference"] is True
    assert "below_reference" in score["flags"] and "single_trial" in score["flags"]
    assert analyzer.summary()["quality"] == "review"


def test_gait_gap_during_the_walk_marks_the_trial_for_review():
    frames = gait_trace(trials=1)
    # Lose the person for 1.5 s in the middle of the first walk (1.0 s to 6.0 s).
    for index in range(int(2.5 * 30), int(4.0 * 30)):
        frames[index] = None
    analyzer = run(frames, "gait-4m")
    trials = events_of(analyzer, "trial")
    assert len(trials) == 1
    assert trials[0]["quality"]["status"] == "review"
    assert trials[0]["quality"]["longest_gap_ms"] >= 1400
    assert "tracking_review" in trials[0]["flags"]
    assert trials[0]["elapsed_s"] == pytest.approx(4.0, abs=2 * FRAME_S)
    assert any("Tracking lost" in cue for cue in trials[0]["cues"])
    assert analyzer.summary()["quality"] == "review"


def test_gait_frontal_view_uses_y_lines_and_the_box_height_confirms_direction():
    frontal = Protocol("gait-4m", "gait", "gait", course=Course("y", 0.55, 0.9, 4.0))
    analyzer = run(frontal_gait_trace(toward_camera=True), frontal)
    trial = events_of(analyzer, "trial")[0]
    # Feet move 0.45 in 5 s; the 0.35 between the lines takes 3.889 s.
    assert trial["elapsed_s"] == pytest.approx(3.889, abs=2 * FRAME_S)
    assert trial["flags"] == [] and trial["quality"]["status"] == "pass"
    away = run(frontal_gait_trace(toward_camera=False), frontal)
    trial = events_of(away, "trial")[0]
    assert "direction_unconfirmed" in trial["flags"] and trial["quality"]["status"] == "review"


def test_gait_timer_waits_for_a_standing_start_behind_the_line():
    timer = GaitSpeedTimer("s", GaitThresholds(ready_ms=500), Course("x", 0.2, 0.8, 4.0))
    # Feet already past the start line: never ready, never timed.
    for index in range(60):
        pose = side_pose(0.3 + index * 0.01)
        sample = {
            "ankle_left": pose.joint("left_ankle")[:2],
            "ankle_right": pose.joint("right_ankle")[:2],
            "box_height": 0.8,
        }
        timer.step(sample, index * FRAME_MS)
    assert timer.state == "idle" and timer.trials == []


def test_tug_phases_and_total_from_the_cue_to_seat_contact():
    frames, cue_ms = tug_trace()
    analyzer = run(frames, "tug", cue_ms=cue_ms, references=(0.3, 1.1))
    phases = [(e["phase"], e["t_ms"]) for e in events_of(analyzer, "phase")]
    names = [name for name, _ in phases]
    assert names == [
        "seated",
        "rising",
        "walking_out",
        "turn",
        "walking_back",
        "sitting",
        "seated",
    ]
    assert events_of(analyzer, "cue")[0]["accepted"] is True
    results = events_of(analyzer, "tug_result")
    assert len(results) == 1
    result = results[0]
    # The descent runs from 9.1 s (1 + 1 + 0.3 + 3 + 0.5 + 3 + 0.3) to 10.1 s; the
    # chair-stand counter reports seat contact when the calibrated leg drop crosses the
    # seated threshold, the midpoint of the range, at 9.6 s. Cue at 1.0 s: 8.6 s.
    assert result["total_s"] == pytest.approx(8.6, abs=3 * FRAME_S)
    assert result["start_rule"] == "cue" and result["cue_ms"] == 1000
    assert result["flags"] == [] and result["quality"]["status"] == "pass"
    durations = result["phases"]
    # The chair-stand counter's seat-off and seat contact are the crossings of the
    # seated threshold (the midpoint of the calibrated range) and the sit starts at the
    # standing threshold (0.65), so the rise it reports is the second half of the 1 s
    # rise and the sit the 0.65 to 0.5 band of the 1 s descent.
    assert durations["rising"] == pytest.approx(550, abs=3 * FRAME_MS)
    assert durations["sitting"] == pytest.approx(150, abs=3 * FRAME_MS)
    assert 3000 <= durations["walking_out"] <= 3500
    assert 500 <= durations["turn"] <= 1000
    assert 2700 <= durations["walking_back"] <= 3500
    assert sum(durations.values()) == result["seated_ms"] - result["first_movement_ms"]
    crossings = [(e["line"], e["direction"]) for e in events_of(analyzer, "line_cross")]
    assert crossings == [("start", "out"), ("marker", "out"), ("marker", "back"), ("start", "back")]
    assert len(events_of(analyzer, "stand")) == 1
    summary = analyzer.summary()
    assert summary["protocol"] == "tug" and summary["exercise"] == "tug"
    score = summary["score"]
    assert score["complete"] and score["total_s"] == result["total_s"]
    assert score["above_reference"] is False and score["reference_s"] == 12.0
    assert summary["quality"] == "pass" and summary["flags"] == []


def test_tug_without_a_cue_times_from_first_movement_and_flags_it():
    frames, _ = tug_trace(out_s=5.0, back_s=5.0, pause_s=1.0)
    analyzer = run(frames, "tug", references=(0.3, 1.1))
    score = analyzer.summary()["score"]
    assert score["start_rule"] == "first_movement" and "cue_missing" in score["flags"]
    # Seat contact (half the range) at 14.1 s, seat-off (half the range) at 1.5 s:
    # 12.6 s, above 12 s.
    assert score["total_s"] == pytest.approx(12.6, abs=0.2)
    assert score["above_reference"] is True and "above_reference" in score["flags"]
    assert analyzer.summary()["quality"] == "pass"


def test_tug_gap_during_the_walk_marks_review_and_an_unfinished_test_is_incomplete():
    frames, cue_ms = tug_trace()
    for index in range(int(3.0 * 30), int(4.5 * 30)):
        frames[index] = None
    analyzer = run(frames, "tug", cue_ms=cue_ms, references=(0.3, 1.1))
    score = analyzer.summary()["score"]
    assert score["complete"] and "tracking_review" in score["flags"]
    assert score["quality"] == "review"
    assert score["total_s"] == pytest.approx(8.6, abs=3 * FRAME_S)
    partial = run(frames[: int(6.0 * 30)], "tug", cue_ms=cue_ms, references=(0.3, 1.1))
    partial_score = partial.summary()["score"]
    assert not partial_score["complete"] and partial_score["total_s"] is None
    assert "incomplete" in partial_score["flags"] and partial.summary()["quality"] == "invalid"


def test_tug_timer_composes_the_chair_stand_counter():
    timer = TugTimer("s")
    assert timer.inner.exercise == "chair_stand" and timer.course.metres == 3.0
    assert PROTOCOLS["tug"].course == Course("x", 0.3, 0.8, 3.0)
    assert PROTOCOLS["gait-4m"].course == Course("x", 0.2, 0.8, 4.0)
    with pytest.raises(ValueError):
        SessionAnalyzer("gait-4m").cue(0)
