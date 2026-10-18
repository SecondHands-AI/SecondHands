"""Perception interface and the ExecuTorch XNNPACK backend.

Decoder tests use a saved reference tensor (the 512 most confident columns of the real
model output for the public `bus.jpg`) and never need the runtime. Backend tests skip
when the exported `.pte`, the sample image, or the `pose` extra is absent.
"""

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np
import pytest

from secondhands.perception.base import COCO_JOINTS, Keypoints, load_backend
from secondhands.perception.executorch_xnnpack import (
    DEFAULT_MODEL_PATH,
    Letterbox,
    decode_pose_output,
    distinct_people,
    letterbox,
    letterbox_geometry,
    select_subject,
)
from secondhands.perception.mediapipe_pose import (
    MediaPipePoseBackend,
    joints_box,
    landmarks_to_joints,
)
from secondhands.perception.subject import Candidate, SubjectSelector, box_iou, parse_roi

FIXTURES = Path(__file__).parent / "fixtures"
TENSOR = FIXTURES / "bus_pose_output_top512.npy"
REFERENCE = FIXTURES / "bus_ultralytics_reference.json"
BUS_IMAGE = Path("artifacts/yolo-pose/bus.jpg")


def _runtime_available():
    try:
        import executorch.runtime  # noqa: F401
    except ImportError:
        return False
    return True


needs_model = pytest.mark.skipif(
    not (DEFAULT_MODEL_PATH.is_file() and BUS_IMAGE.is_file() and _runtime_available()),
    reason="requires the exported .pte, artifacts/yolo-pose/bus.jpg, and the pose extra",
)


def _reference():
    return json.loads(REFERENCE.read_text())


def test_keypoints_validate_ranges_and_round_trip():
    joints = tuple((0.1 * i / 17, 0.5, 0.9) for i in range(17))
    keypoints = Keypoints(joints, (640, 480), 12.5, "test", "model", 0.8)
    assert keypoints.joint("left_hip") == joints[11]
    assert Keypoints.from_dict(keypoints.to_dict()).image_size == (640, 480)
    with pytest.raises(ValueError, match="17 joints"):
        Keypoints(joints[:16], (640, 480), 0, "test", "model", 0.8)
    with pytest.raises(ValueError, match=r"\[0, 1\]"):
        Keypoints(((1.5, 0, 0),) + joints[1:], (640, 480), 0, "test", "model", 0.8)


def test_letterbox_geometry_matches_ultralytics_for_bus():
    box = letterbox_geometry(810, 1080, 640)
    assert box == Letterbox(640 / 1080, 80, 0, (810, 1080), 640)
    boxed, box = letterbox(np.zeros((1080, 810, 3), dtype=np.uint8), 640)
    assert boxed.shape == (640, 640, 3)
    assert int(boxed[0, 0, 0]) == 114 and int(boxed[320, 320, 0]) == 0


def test_decoder_on_reference_tensor_yields_17_normalized_joints():
    output = np.load(TENSOR)
    assert output.shape == (56, 512)
    detections = decode_pose_output(output, letterbox_geometry(810, 1080))
    assert len(detections) >= 3 and len(detections) == len(distinct_people(output, 0.25))
    for detection in detections:
        assert detection.joints.shape == (len(COCO_JOINTS), 3)
        assert np.all(detection.joints >= 0) and np.all(detection.joints <= 1)
        x0, y0, x1, y1 = detection.box
        assert 0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1
    # The most confident column is the cropped person at the right edge, with no nose.
    assert detections[0].joints[0, 0] > 0.9 and detections[0].joints[0, 2] < 0.5
    # The subject selector prefers the large full person on the left, whose nose is visible.
    chosen = select_subject(detections, SubjectSelector())
    assert chosen is not None
    detection, selection = chosen
    assert 0.1 < detection.joints[0, 0] < 0.25 and detection.joints[0, 2] > 0.9
    assert detection.confidence > 0.8
    assert selection.lock == "acquired" and selection.candidates == len(detections)


def test_decoder_returns_nothing_without_a_person_and_rejects_bad_shapes():
    empty = decode_pose_output(np.zeros((1, 56, 8400), np.float32), letterbox_geometry(8, 8))
    assert empty == []
    assert select_subject(empty, SubjectSelector()) is None
    with pytest.raises(ValueError, match="56"):
        decode_pose_output(np.zeros((1, 55, 8400), np.float32), letterbox_geometry(8, 8))


def _candidate(cx, cy, w, h, confidence=0.9, index=0):
    return Candidate((cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2), confidence, index)


def test_selector_prefers_a_big_centred_person_over_a_small_off_centre_one():
    big = _candidate(0.5, 0.55, 0.2, 0.6, index=0)
    small = _candidate(0.15, 0.3, 0.05, 0.15, index=1)
    selection = SubjectSelector().select([small, big])
    assert selection.candidate is big and selection.lock == "acquired"
    assert selection.candidates == 2
    # Proximity to the centre breaks a tie in area; area alone wins against a far corner.
    edge = _candidate(0.1, 0.5, 0.2, 0.6, index=2)
    middle = _candidate(0.5, 0.5, 0.2, 0.6, index=3)
    assert SubjectSelector().select([edge, middle]).candidate is middle
    corner = _candidate(0.9, 0.1, 0.2, 0.3, index=4)
    assert SubjectSelector().select([corner, middle]).candidate is middle


def test_selector_lock_persists_when_a_larger_bystander_appears_and_then_reacquires():
    selector = SubjectSelector(lost_frames=2)
    subject = _candidate(0.5, 0.55, 0.2, 0.6, index=0)
    assert selector.select([subject]).lock == "acquired"
    bystander = _candidate(0.45, 0.5, 0.5, 1.0, index=1)
    moved = _candidate(0.52, 0.55, 0.2, 0.6, index=0)
    selection = selector.select([bystander, moved])
    assert selection.candidate is moved and selection.lock == "held"
    assert selection.score == pytest.approx(box_iou(subject.box, moved.box))
    # Subject missing: nothing is reported until the grace period ends, then re-score.
    elsewhere = _candidate(0.85, 0.5, 0.2, 0.6, index=5)
    assert selector.select([elsewhere]) is None
    assert selector.select([elsewhere]) is None
    selection = selector.select([elsewhere])
    assert selection.candidate is elsewhere and selection.lock == "reacquired"
    selector.reset()
    assert selector.select([elsewhere]).lock == "acquired"


def test_selector_roi_excludes_boxes_outside_it():
    selector = SubjectSelector(roi=(0.3, 0.0, 0.7, 1.0))
    outside = _candidate(0.15, 0.5, 0.3, 1.0, index=0)
    inside = _candidate(0.5, 0.5, 0.1, 0.4, index=1)
    assert selector.select([outside]) is None
    selection = selector.select([outside, inside])
    assert selection.candidate is inside and selection.candidates == 1
    assert parse_roi("0.3,0,0.7,1") == (0.3, 0.0, 0.7, 1.0) and parse_roi(None) is None
    with pytest.raises(ValueError, match="roi"):
        SubjectSelector(roi=(0.7, 0.0, 0.3, 1.0))
    with pytest.raises(ValueError, match="four"):
        parse_roi("0.3,0.7")


def test_load_backend_rejects_unknown_names():
    with pytest.raises(ValueError, match="Unknown pose backend"):
        load_backend("openpose")


def test_mediapipe_landmarks_map_to_coco_order_and_missing_bundle_is_clear(tmp_path):
    landmarks = [NS(x=i / 40, y=0.5, visibility=0.9) for i in range(33)]
    joints = landmarks_to_joints(landmarks)
    assert len(joints) == 17
    assert joints[11] == (23 / 40, 0.5, 0.9)  # left hip is MediaPipe landmark 23
    assert joints_box(joints) == (0.0, 0.5, 28 / 40, 0.5)
    with pytest.raises(ValueError):
        landmarks_to_joints(landmarks[:10])
    with pytest.raises(FileNotFoundError, match="pose bundle"):
        MediaPipePoseBackend(tmp_path / "missing.task")


def test_help_does_not_need_the_runtime():
    result = subprocess.run(
        [sys.executable, "-m", "secondhands.perception", "--help"], capture_output=True, text=True
    )
    assert result.returncode == 0 and "image" in result.stdout and "video" in result.stdout


def test_missing_model_is_actionable(tmp_path):
    result = subprocess.run(
        [sys.executable, "-m", "secondhands.perception", "image", "missing.png"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 2 and "error:" in result.stderr and result.stdout == ""
    with pytest.raises(FileNotFoundError, match="download-pose-model"):
        load_backend("executorch-xnnpack", model_path=tmp_path / "none.pte")


@needs_model
def test_backend_finds_the_person_on_bus_within_reference():
    import cv2

    rgb = cv2.cvtColor(cv2.imread(str(BUS_IMAGE)), cv2.COLOR_BGR2RGB)
    backend = load_backend("executorch-xnnpack")
    try:
        result = backend.infer(rgb)
    finally:
        backend.close()
    assert result is not None
    assert result.runtime == "executorch-xnnpack" and result.model == "yolo11n-pose"
    assert result.image_size == (810, 1080)
    assert result.joint("nose")[2] > 0.5
    assert result.inference_ms > 0
    assert result.lock == "acquired" and result.candidates >= 3 and result.box is not None
    assert Keypoints.from_dict(result.to_dict()).box == pytest.approx(result.box, abs=1e-3)
    pixels = np.array([[x * 810, y * 1080, c] for x, y, c in result.joints])
    worst = None
    for people in ("people_executorch", "people_pytorch"):
        for person in _reference()[people]:
            reference = np.array(person["keypoints"])
            visible = (reference[:, 2] > 0.5) & (pixels[:, 2] > 0.5)
            if visible.sum() < 10:
                continue
            diff = np.linalg.norm(pixels[visible, :2] - reference[visible, :2], axis=1)
            if np.median(diff) < 20:
                worst = diff.max() if worst is None else min(worst, diff.max())
                break
        else:
            pytest.fail(f"no {people} person matched the backend output")
    assert worst is not None and worst < 20


@needs_model
def test_backend_returns_none_without_a_person():
    backend = load_backend("executorch-xnnpack")
    try:
        assert backend.infer(np.zeros((480, 640, 3), dtype=np.uint8)) is None
        with pytest.raises(ValueError, match="RGB"):
            backend.infer(np.zeros((480, 640), dtype=np.uint8))
    finally:
        backend.close()


@needs_model
def test_cli_image_prints_one_json_line():
    result = subprocess.run(
        [sys.executable, "-m", "secondhands.perception", "image", str(BUS_IMAGE)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    lines = [line for line in result.stdout.splitlines() if line.startswith("{")]
    assert len(lines) == 1
    record = json.loads(lines[0])
    assert record["type"] == "pose" and len(record["keypoints"]) == 17
    assert record["runtime"] == "executorch-xnnpack"
    assert record["lock"] == "acquired" and record["candidates"] >= 3 and len(record["box"]) == 4
