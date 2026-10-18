"""Explicitly synthetic replay backend: a scripted figure, no camera, no model, no imagery.

The synthetic clock advances 100 ms per pulled frame. During setup the figure holds the pose the
next reference needs; during an attempt it performs five deterministic full stands.
"""

from math import cos, pi

from .base import Frame, PoseBackend

RUNTIME = "synthetic-replay"
MODEL = "synthetic-5xsts-script-v1"
FRAME_STEP_MS = 100
WIDTH, HEIGHT = 640, 480

# Normalized frontal figure: (x, y) seated and standing for each COCO joint.
SEATED = {
    "nose": (0.50, 0.30),
    "left_eye": (0.52, 0.28),
    "right_eye": (0.48, 0.28),
    "left_ear": (0.55, 0.29),
    "right_ear": (0.45, 0.29),
    "left_shoulder": (0.60, 0.42),
    "right_shoulder": (0.40, 0.42),
    "left_elbow": (0.47, 0.50),
    "right_elbow": (0.53, 0.50),
    "left_wrist": (0.40, 0.47),
    "right_wrist": (0.60, 0.47),
    "left_hip": (0.57, 0.66),
    "right_hip": (0.43, 0.66),
    "left_knee": (0.60, 0.72),
    "right_knee": (0.40, 0.72),
    "left_ankle": (0.60, 0.93),
    "right_ankle": (0.40, 0.93),
}
STANDING = {
    "nose": (0.50, 0.12),
    "left_eye": (0.52, 0.10),
    "right_eye": (0.48, 0.10),
    "left_ear": (0.55, 0.11),
    "right_ear": (0.45, 0.11),
    "left_shoulder": (0.60, 0.24),
    "right_shoulder": (0.40, 0.24),
    "left_elbow": (0.47, 0.32),
    "right_elbow": (0.53, 0.32),
    "left_wrist": (0.40, 0.29),
    "right_wrist": (0.60, 0.29),
    "left_hip": (0.56, 0.50),
    "right_hip": (0.44, 0.50),
    "left_knee": (0.57, 0.74),
    "right_knee": (0.43, 0.74),
    "left_ankle": (0.58, 0.95),
    "right_ankle": (0.42, 0.95),
}
CONFIDENCE = 0.95

# One scripted cycle: rise, stand, lower, sit (milliseconds).
RISE_MS, STAND_MS, LOWER_MS, SIT_MS = 800, 500, 800, 700
CYCLE_MS = RISE_MS + STAND_MS + LOWER_MS + SIT_MS
CYCLES = 5


def smoothstep(fraction):
    fraction = min(1.0, max(0.0, fraction))
    return 0.5 - 0.5 * cos(pi * fraction)


def script_position(ms_since_cue):
    """Return the standing fraction (0 seated, 1 standing) of the scripted attempt."""
    if ms_since_cue < 0:
        return 0.0
    cycle, phase_ms = divmod(ms_since_cue, CYCLE_MS)
    if cycle >= CYCLES:
        return 0.0
    if phase_ms < RISE_MS:
        return smoothstep(phase_ms / RISE_MS)
    phase_ms -= RISE_MS
    if phase_ms < STAND_MS:
        return 1.0
    phase_ms -= STAND_MS
    if phase_ms < LOWER_MS:
        return 1.0 - smoothstep(phase_ms / LOWER_MS)
    return 0.0


def figure(fraction):
    """Interpolate the synthetic figure between the seated and standing poses."""
    keypoints = []
    for name in SEATED:
        (sx, sy), (tx, ty) = SEATED[name], STANDING[name]
        keypoints.append([sx + (tx - sx) * fraction, sy + (ty - sy) * fraction, CONFIDENCE])
    return keypoints


class ReplayBackend(PoseBackend):
    source = "replay"
    runtime = RUNTIME
    model = MODEL

    def __init__(self):
        self.clock_ms = 0
        self.frame_id = 0
        self.stage = "seated"
        self.cue_ms = None
        self.opened = False

    def open(self, camera_index):
        self.opened = True
        return 0.0

    def now_ms(self):
        return self.clock_ms

    def set_stage(self, stage, since_ms=None):
        self.stage = stage
        self.cue_ms = since_ms if stage == "running" else None

    def frame(self):
        if not self.opened:
            raise RuntimeError("Replay is not open")
        self.clock_ms += FRAME_STEP_MS
        self.frame_id += 1
        if self.stage == "running" and self.cue_ms is not None:
            fraction = script_position(self.clock_ms - self.cue_ms)
        elif self.stage == "standing":
            fraction = 1.0
        else:
            fraction = 0.0
        return Frame(
            frame_id=self.frame_id,
            captured_ms=self.clock_ms,
            keypoints=figure(fraction),
            width=WIDTH,
            height=HEIGHT,
            inference_ms=0.0,
            jpeg=None,
        )

    def close(self):
        self.opened = False
