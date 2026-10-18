"""Hands-free start and stop: a raised hand, held briefly, then a short countdown; both
hands raised, held longer, to stop.

A person doing a test alone cannot press Start and be seated at the same time. With
hands-free start the camera runs first and analysis waits. When either wrist is held
above the head for `hold_ms`, a countdown of `countdown_s` seconds runs, and then the
attempt begins, so the test clock starts with the person already in position. The
gesture reuses the pose keypoints that the tracker already computes; no extra model
runs and no audio is captured.

Timing uses the frame timestamps, so the behaviour does not depend on the frame rate.
"""

from dataclasses import dataclass, replace

from secondhands.perception.base import Keypoints

NOSE, LEFT_SHOULDER, RIGHT_SHOULDER, LEFT_WRIST, RIGHT_WRIST = 0, 5, 6, 9, 10
DEFAULT_HOLD_MS = 800
DEFAULT_COUNTDOWN_S = 3
DEFAULT_MIN_CONFIDENCE = 0.4
DEFAULT_STOP_HOLD_MS = 1500


def hand_raised(
    keypoints: Keypoints | None, min_confidence: float = DEFAULT_MIN_CONFIDENCE
) -> bool:
    """True when a confident wrist is above the head (image y grows downwards).

    The head reference is the nose; without a confident nose it is the higher shoulder
    raised by a quarter of the shoulder width, which still needs a clearly lifted arm.
    """
    if keypoints is None:
        return False
    joints = keypoints.joints
    nose = joints[NOSE]
    left, right = joints[LEFT_SHOULDER], joints[RIGHT_SHOULDER]
    if nose[2] >= min_confidence:
        head_y = nose[1]
    elif left[2] >= min_confidence and right[2] >= min_confidence:
        head_y = min(left[1], right[1]) - abs(left[0] - right[0]) / 4
    else:
        return False
    return any(
        joints[wrist][2] >= min_confidence and joints[wrist][1] < head_y
        for wrist in (LEFT_WRIST, RIGHT_WRIST)
    )


@dataclass
class StartGesture:
    """Waits for a held raised hand, then counts down; `step` reports what changed."""

    hold_ms: float = DEFAULT_HOLD_MS
    countdown_s: int = DEFAULT_COUNTDOWN_S
    min_confidence: float = DEFAULT_MIN_CONFIDENCE
    state: str = "waiting"  # waiting -> countdown -> go
    _raised_since: float | None = None
    _countdown_from: float | None = None
    _remaining: int | None = None

    def step(self, keypoints: Keypoints | None, t_ms: float) -> dict | None:
        """One frame. Returns an `arming` message when the state or countdown changes."""
        if self.state == "waiting":
            # One hand only: both hands up is the stop signal.
            if not hand_raised(keypoints, self.min_confidence) or both_hands_raised(
                keypoints, self.min_confidence
            ):
                self._raised_since = None
                return None
            if self._raised_since is None:
                self._raised_since = t_ms
            if t_ms - self._raised_since < self.hold_ms:
                return None
            self.state = "countdown"
            self._countdown_from = t_ms
            self._remaining = self.countdown_s
            return {"type": "arming", "state": "countdown", "remaining_s": self.countdown_s}
        if self.state == "countdown":
            elapsed_s = (t_ms - self._countdown_from) / 1000
            remaining = self.countdown_s - int(elapsed_s)
            if remaining <= 0:
                self.state = "go"
                return {"type": "arming", "state": "go", "remaining_s": 0}
            if remaining != self._remaining:
                self._remaining = remaining
                return {"type": "arming", "state": "countdown", "remaining_s": remaining}
        return None


def both_hands_raised(
    keypoints: Keypoints | None, min_confidence: float = DEFAULT_MIN_CONFIDENCE
) -> bool:
    """True when both wrists are above the head: the stop signal."""
    if keypoints is None:
        return False
    joints = keypoints.joints
    left, right = joints[LEFT_WRIST], joints[RIGHT_WRIST]
    if left[2] < min_confidence or right[2] < min_confidence:
        return False
    return hand_raised(_only_wrist(keypoints, LEFT_WRIST), min_confidence) and hand_raised(
        _only_wrist(keypoints, RIGHT_WRIST), min_confidence
    )


def _only_wrist(keypoints: Keypoints, wrist: int) -> Keypoints:
    """The same pose with the other wrist hidden, so `hand_raised` tests one wrist."""
    other = RIGHT_WRIST if wrist == LEFT_WRIST else LEFT_WRIST
    joints = list(keypoints.joints)
    joints[other] = (joints[other][0], joints[other][1], 0.0)
    return replace(keypoints, joints=tuple(joints))


@dataclass
class StopGesture:
    """Both hands held above the head for `hold_ms` asks to stop and save.

    None of the protocols raises both wrists above the head, so the signal cannot be
    confused with the test movement. It fires once.
    """

    hold_ms: float = DEFAULT_STOP_HOLD_MS
    min_confidence: float = DEFAULT_MIN_CONFIDENCE
    fired: bool = False
    _since: float | None = None

    def step(self, keypoints: Keypoints | None, t_ms: float) -> dict | None:
        if self.fired:
            return None
        if not both_hands_raised(keypoints, self.min_confidence):
            self._since = None
            return None
        if self._since is None:
            self._since = t_ms
        if t_ms - self._since < self.hold_ms:
            return None
        self.fired = True
        return {"type": "gesture", "action": "stop"}
