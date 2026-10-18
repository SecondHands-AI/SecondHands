"""Synthetic walking traces for the gait-speed and timed-up-and-go tests.

A frame is a `Keypoints` or `None` (no person). `side_pose` places a person seen from the
side at a horizontal position with a given leg drop; `frontal_pose` places a person
walking toward the camera, with the ankles at a vertical position and a body box whose
height grows with proximity. Every trace runs at 30 frames per second.
"""

from secondhands.perception.base import COCO_JOINTS, Keypoints

IMAGE = (640, 480)
FPS = 30
FRAME_MS = 1000 / FPS


def side_pose(x: float, drop: float = 1.1, confidence: float = 0.9) -> Keypoints:
    """A person at horizontal position `x` (normalised), torso length 0.2, knees `drop`
    torso lengths below the hips, the two ankles one stride width apart around `x`."""
    joints = {name: (x, 0.2, confidence) for name in COCO_JOINTS}
    joints["left_shoulder"] = (x, 0.3, confidence)
    joints["right_shoulder"] = (x, 0.3, confidence)
    joints["left_hip"] = (x, 0.5, confidence)
    joints["right_hip"] = (x, 0.5, confidence)
    knee_y = 0.5 + drop * 0.2
    joints["left_knee"] = (x, knee_y, confidence)
    joints["right_knee"] = (x, knee_y, confidence)
    ankle_y = min(knee_y + 0.2, 1.0)
    joints["left_ankle"] = (min(x + 0.02, 1.0), ankle_y, confidence)
    joints["right_ankle"] = (max(x - 0.02, 0.0), ankle_y, confidence)
    box = (max(x - 0.1, 0.0), 0.1, min(x + 0.1, 1.0), ankle_y)
    return Keypoints(
        tuple(joints[name] for name in COCO_JOINTS), IMAGE, 5.0, "test", "synthetic", 0.95, box
    )


def frontal_pose(ankle_y: float, box_height: float, confidence: float = 0.9) -> Keypoints:
    """A person facing the camera whose feet are at `ankle_y` and whose box is `box_height` tall."""
    top = max(ankle_y - box_height, 0.0)
    scale = box_height
    joints = {name: (0.5, top, confidence) for name in COCO_JOINTS}
    joints["left_shoulder"] = (0.5 - 0.1 * scale, top + 0.2 * scale, confidence)
    joints["right_shoulder"] = (0.5 + 0.1 * scale, top + 0.2 * scale, confidence)
    joints["left_hip"] = (0.5 - 0.05 * scale, top + 0.5 * scale, confidence)
    joints["right_hip"] = (0.5 + 0.05 * scale, top + 0.5 * scale, confidence)
    joints["left_knee"] = (0.5 - 0.05 * scale, top + 0.8 * scale, confidence)
    joints["right_knee"] = (0.5 + 0.05 * scale, top + 0.8 * scale, confidence)
    joints["left_ankle"] = (0.5 - 0.05 * scale, ankle_y, confidence)
    joints["right_ankle"] = (0.5 + 0.05 * scale, ankle_y, confidence)
    box = (0.5 - 0.2 * scale, top, 0.5 + 0.2 * scale, ankle_y)
    return Keypoints(
        tuple(joints[name] for name in COCO_JOINTS), IMAGE, 5.0, "test", "synthetic", 0.95, box
    )


def ramp(start: float, end: float, seconds: float) -> list[float]:
    frames = max(int(round(seconds * FPS)), 1)
    return [start + (end - start) * (i + 1) / frames for i in range(frames)]


def hold(value: float, seconds: float) -> list[float]:
    return [value] * int(round(seconds * FPS))


def gait_trace(walk_1_s: float = 5.0, walk_2_s: float = 6.5, trials: int = 2) -> list:
    """Side view: stand at x=0.15, walk to 0.9, return, walk again. With the default
    course (start 0.2, finish 0.8, 4 m) the first walk covers the 4 m in
    `walk_1_s * 0.6 / 0.75` seconds (4.0 s for the default), the second in 5.2 s."""
    xs: list[float] = hold(0.15, 1.0)
    for index in range(trials):
        seconds = walk_1_s if index == 0 else walk_2_s
        xs += ramp(0.15, 0.9, seconds) + hold(0.9, 1.0) + ramp(0.9, 0.15, 3.0) + hold(0.15, 1.0)
    return [side_pose(x) for x in xs]


def frontal_gait_trace(toward_camera: bool = True) -> list:
    """Frontal view: feet move from y=0.5 to y=0.95 over 5 s while the box grows from
    0.3 to 0.8 (toward the camera) or shrinks (away: the direction check must fail)."""
    ys = hold(0.5, 1.0) + ramp(0.5, 0.95, 5.0) + hold(0.95, 0.5)
    heights = hold(0.3, 1.0) + ramp(0.3, 0.8, 5.0) + hold(0.8, 0.5)
    if not toward_camera:
        heights = [1.1 - h for h in heights]
    return [frontal_pose(y, h) for y, h in zip(ys, heights, strict=True)]


def tug_trace(
    out_s: float = 3.0, back_s: float = 3.0, pause_s: float = 0.5, chair_x: float = 0.25
) -> list:
    """Side view TUG: seated at the chair, rise over 1 s, walk out to x=0.9, pause, walk
    back, sit over 1 s, rest. Returns `(frames, cue_ms)` with the cue at 1.0 s."""
    seated, standing = 0.3, 1.1
    frames: list = []
    frames += [side_pose(chair_x, d) for d in hold(seated, 1.0)]
    frames += [side_pose(chair_x, d) for d in ramp(seated, standing, 1.0)]
    frames += [side_pose(chair_x, standing) for _ in hold(0, 0.3)]
    frames += [side_pose(x, standing) for x in ramp(chair_x, 0.9, out_s)]
    frames += [side_pose(0.9, standing) for _ in hold(0, pause_s)]
    frames += [side_pose(x, standing) for x in ramp(0.9, chair_x, back_s)]
    frames += [side_pose(chair_x, standing) for _ in hold(0, 0.3)]
    frames += [side_pose(chair_x, d) for d in ramp(standing, seated, 1.0)]
    frames += [side_pose(chair_x, d) for d in hold(seated, 1.0)]
    return frames, 1000.0
