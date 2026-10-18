"""Per-frame geometry from COCO-17 keypoints. Pure functions; None means unavailable, never NaN.

Coordinates are normalized to the image. Horizontal values are multiplied by the aspect ratio so
distances and angles use equal units on both axes. Angles are projected 2D angles from one RGB
camera, not anatomical joint angles.
"""

from dataclasses import dataclass
from math import acos, atan2, degrees, hypot

from secondhands.perception.base import JOINT_INDEX


@dataclass(frozen=True)
class Features:
    valid: bool
    reasons: tuple[str, ...]
    hip_height: float | None
    torso_length: float | None
    leg_drop: float | None
    left_knee: float | None
    right_knee: float | None
    trunk_lean: float | None
    visible: int

    def to_dict(self):
        return {
            "hip_height": self.hip_height,
            "torso_length": self.torso_length,
            "leg_drop": self.leg_drop,
            "left_knee": self.left_knee,
            "right_knee": self.right_knee,
            "trunk_lean": self.trunk_lean,
        }


UNAVAILABLE = Features(False, ("no person tracked",), None, None, None, None, None, None, 0)


def joint_angle(a, b, c):
    """Angle at b in degrees between rays b->a and b->c, or None when degenerate."""
    v1 = (a[0] - b[0], a[1] - b[1])
    v2 = (c[0] - b[0], c[1] - b[1])
    norm = hypot(*v1) * hypot(*v2)
    if norm == 0:
        return None
    cosine = max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / norm))
    return degrees(acos(cosine))


def compute_features(keypoints, width, height, min_confidence):
    """Compute the frame features used by the five-stand engine."""
    if not keypoints:
        return UNAVAILABLE
    aspect = width / height if height else 1.0

    def point(name):
        x, y, confidence = keypoints[JOINT_INDEX[name]]
        return (x * aspect, y) if confidence >= min_confidence else None

    joints = {name: point(name) for name in JOINT_INDEX}
    visible = sum(1 for value in joints.values() if value is not None)
    reasons = []
    hips = joints["left_hip"], joints["right_hip"]
    shoulders = joints["left_shoulder"], joints["right_shoulder"]
    knees = [k for k in (joints["left_knee"], joints["right_knee"]) if k is not None]
    if None in hips:
        reasons.append("hips not tracked")
    if None in shoulders:
        reasons.append("shoulders not tracked")
    if not knees:
        reasons.append("knees not tracked")

    hip_height = torso_length = leg_drop = trunk_lean = None
    if None not in hips:
        hip_mid = ((hips[0][0] + hips[1][0]) / 2, (hips[0][1] + hips[1][1]) / 2)
        hip_height = 1.0 - hip_mid[1]
        if None not in shoulders:
            shoulder_mid = (
                (shoulders[0][0] + shoulders[1][0]) / 2,
                (shoulders[0][1] + shoulders[1][1]) / 2,
            )
            torso_length = hypot(shoulder_mid[0] - hip_mid[0], shoulder_mid[1] - hip_mid[1])
            trunk_lean = abs(
                degrees(atan2(shoulder_mid[0] - hip_mid[0], hip_mid[1] - shoulder_mid[1]))
            )
            if knees and torso_length > 0.02:
                knee_y = sum(k[1] for k in knees) / len(knees)
                leg_drop = (knee_y - hip_mid[1]) / torso_length
            elif knees:
                reasons.append("torso too short to normalize")

    def knee(side):
        hip, knee_point, ankle = (
            joints[f"{side}_hip"],
            joints[f"{side}_knee"],
            joints[f"{side}_ankle"],
        )
        if None in (hip, knee_point, ankle):
            return None
        return joint_angle(hip, knee_point, ankle)

    valid = leg_drop is not None
    return Features(
        valid=valid,
        reasons=tuple(reasons),
        hip_height=hip_height,
        torso_length=torso_length,
        leg_drop=leg_drop,
        left_knee=knee("left"),
        right_knee=knee("right"),
        trunk_lean=trunk_lean,
        visible=visible,
    )
