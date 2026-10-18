"""Perception checks that need no model: landmark mapping and the synthetic replay script."""

from types import SimpleNamespace

from secondhands.perception.base import COCO_JOINTS, MEDIAPIPE_TO_COCO, check_keypoints
from secondhands.perception.mediapipe_pose import landmarks_to_coco
from secondhands.perception.replay import CYCLE_MS, ReplayBackend, script_position


def test_mediapipe_landmarks_map_to_coco_with_combined_confidence():
    landmarks = [
        SimpleNamespace(x=i / 100, y=0.5, visibility=0.9, presence=0.6 if i == 25 else 0.95)
        for i in range(33)
    ]
    landmarks[28] = SimpleNamespace(x=1.2, y=0.5, visibility=0.9, presence=0.9)
    keypoints = landmarks_to_coco(landmarks)
    assert len(keypoints) == len(COCO_JOINTS) == 17
    assert keypoints[0] == [0.0, 0.5, 0.9]
    assert keypoints[13][2] == 0.6  # left knee: min(visibility, presence)
    assert keypoints[16][2] == 0.0  # right ankle outside the image
    assert [round(k[0] * 100) for k in keypoints[:16]] == list(MEDIAPIPE_TO_COCO[:16])
    assert check_keypoints(keypoints) == keypoints


def test_replay_is_deterministic_and_labelled_synthetic():
    first, second = ReplayBackend(), ReplayBackend()
    for backend in (first, second):
        backend.open(0)
        backend.set_stage("running", 0)
    frames = [(first.frame(), second.frame()) for _ in range(40)]
    assert all(a.keypoints == b.keypoints and a.captured_ms == b.captured_ms for a, b in frames)
    assert frames[0][0].captured_ms == 100 and frames[1][0].captured_ms == 200
    assert frames[0][0].jpeg is None and frames[0][0].inference_ms == 0.0
    assert first.runtime == "synthetic-replay"
    assert "synthetic" in first.model
    assert script_position(-1) == 0.0 and script_position(5 * CYCLE_MS + 1) == 0.0
    assert script_position(800) == 1.0
    first.close()
    second.close()
