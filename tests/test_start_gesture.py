from secondhands.analysis.start_gesture import StartGesture, hand_raised
from secondhands.perception.base import Keypoints


def pose(wrist_y=0.6, nose_conf=0.9, wrist_conf=0.9, side=9):
    joints = [(0.5, 0.6, 0.9)] * 17
    joints[0] = (0.5, 0.2, nose_conf)
    joints[5], joints[6] = (0.45, 0.3, 0.9), (0.55, 0.3, 0.9)
    joints[side] = (0.4, wrist_y, wrist_conf)
    return Keypoints(tuple(joints), (640, 480), 1.0, "fake", "fake", 0.9)


def test_wrist_above_the_nose_is_a_raised_hand():
    assert hand_raised(pose(wrist_y=0.1))
    assert hand_raised(pose(wrist_y=0.1, side=10))
    assert not hand_raised(pose(wrist_y=0.25))  # at the chin, not above the head
    assert not hand_raised(pose(wrist_y=0.1, wrist_conf=0.1))
    assert not hand_raised(None)


def test_without_a_nose_the_shoulders_set_the_head_line():
    assert hand_raised(pose(wrist_y=0.2, nose_conf=0.0))  # line at 0.3 - 0.1/4
    assert not hand_raised(pose(wrist_y=0.28, nose_conf=0.0))


def test_held_hand_starts_a_countdown_then_go():
    gesture = StartGesture(hold_ms=800, countdown_s=3)
    up, down = pose(wrist_y=0.1), pose()
    assert gesture.step(up, 0) is None
    assert gesture.step(down, 400) is None  # dropped before the hold: start over
    assert gesture.step(up, 500) is None
    assert gesture.step(up, 1200) is None
    assert gesture.step(up, 1300) == {"type": "arming", "state": "countdown", "remaining_s": 3}
    changes = [gesture.step(down, t) for t in range(1400, 4400, 100)]
    seen = [c for c in changes if c]
    assert [c["remaining_s"] for c in seen] == [2, 1, 0]
    assert seen[-1]["state"] == "go" and gesture.state == "go"
    assert gesture.step(up, 5000) is None


def both_up():
    joints = list(pose(wrist_y=0.1).joints)
    joints[10] = (0.6, 0.1, 0.9)
    return Keypoints(tuple(joints), (640, 480), 1.0, "fake", "fake", 0.9)


def test_both_hands_held_up_asks_to_stop_once():
    from secondhands.analysis.start_gesture import StopGesture, both_hands_raised

    assert both_hands_raised(both_up()) and not both_hands_raised(pose(wrist_y=0.1))
    gesture = StopGesture(hold_ms=1500)
    assert gesture.step(both_up(), 0) is None
    assert gesture.step(pose(wrist_y=0.1), 700) is None  # one hand down: start over
    assert gesture.step(both_up(), 800) is None
    assert gesture.step(both_up(), 2300) == {"type": "gesture", "action": "stop"}
    assert gesture.step(both_up(), 4000) is None


def test_both_hands_up_never_starts_the_countdown():
    gesture = StartGesture(hold_ms=800)
    for t in range(0, 3000, 100):
        assert gesture.step(both_up(), t) is None
    assert gesture.state == "waiting"
