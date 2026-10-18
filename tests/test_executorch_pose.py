"""Pure preprocessing and decoding checks for the ExecuTorch YOLO-pose adapter.

No .pte, torch, or executorch is needed: the decoder is exercised on synthetic tensors with known
contents. Only NumPy is required; the module skips when it is absent.
"""

import os
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

from secondhands.perception.base import check_keypoints  # noqa: E402
from secondhands.perception.executorch_pose import (  # noqa: E402
    DEFAULT_MODEL_PATH,
    OUTPUT_ROWS,
    RUNTIME,
    ExecuTorchPose,
    decode_output,
    detect_people,
    letterbox,
    letterbox_geometry,
    metadata_input_size,
    model_name,
    nms,
    person_keypoints,
    resolve_model_path,
    select_person,
    to_input_tensor,
)

SIZE = 640


def candidate(cx, cy, w, h, score, joints):
    """Build one 56-value column: box, person confidence, 17 (x, y, conf) joints in input pixels."""
    row = [cx, cy, w, h, score]
    for x, y, c in joints:
        row.extend([x, y, c])
    assert len(row) == OUTPUT_ROWS
    return row


def joints_at(x, y, confidence=0.9):
    return [(x + i, y + 2 * i, confidence) for i in range(17)]


def raw_output(*columns, anchors=8400):
    """Pack candidates into the exported (1, 56, N) layout with zero-score padding anchors."""
    out = np.zeros((1, OUTPUT_ROWS, anchors), dtype=np.float32)
    for index, column in enumerate(columns):
        out[0, :, index] = column
    return out


# ------------------------------------------------------------------------------ preprocessing


def test_letterbox_geometry_matches_ultralytics_for_landscape_and_portrait():
    # 1280x720 -> scale 0.5, 640x360 resized, 140 px top pad, 0 left pad.
    assert letterbox_geometry(1280, 720, SIZE) == (0.5, 0, 140, 640, 360)
    # 480x640 portrait -> scale 1.0, 80 px left pad.
    assert letterbox_geometry(480, 640, SIZE) == (1.0, 80, 0, 480, 640)
    # Odd padding uses Ultralytics' round(pad - 0.1) on the top-left side: 640x350 -> pad 145.
    scale, left, top, w, h = letterbox_geometry(640, 350, SIZE)
    assert (scale, left, top, w, h) == (1.0, 0, 145, 640, 350)
    with pytest.raises(ValueError):
        letterbox_geometry(0, 10, SIZE)


def test_letterbox_pads_with_114_and_keeps_content_centred():
    image = np.full((360, 640, 3), 200, dtype=np.uint8)
    boxed, geometry = letterbox(image, SIZE)
    assert boxed.shape == (SIZE, SIZE, 3) and boxed.dtype == np.uint8
    assert geometry == (1.0, 0, 140, 640, 360)
    assert (boxed[:140] == 114).all() and (boxed[500:] == 114).all()
    assert (boxed[140:500] == 200).all()


def test_letterbox_resizes_larger_input():
    pytest.importorskip("cv2")
    image = np.zeros((720, 1280, 3), dtype=np.uint8)
    image[:, :640] = 255  # left half white
    boxed, geometry = letterbox(image, SIZE)
    assert geometry == (0.5, 0, 140, 640, 360)
    assert boxed[300, 100].tolist() == [255, 255, 255]
    assert boxed[300, 500].tolist() == [0, 0, 0]
    assert boxed[50, 100].tolist() == [114, 114, 114]


def test_input_tensor_is_nchw_float_in_unit_range():
    boxed = np.zeros((4, 4, 3), dtype=np.uint8)
    boxed[0, 0] = (255, 0, 51)
    tensor = to_input_tensor(boxed)
    assert tensor.shape == (1, 3, 4, 4) and tensor.dtype == np.float32
    assert tensor.flags["C_CONTIGUOUS"]
    assert tensor[0, 0, 0, 0] == 1.0 and tensor[0, 1, 0, 0] == 0.0
    assert tensor[0, 2, 0, 0] == pytest.approx(0.2)


# ----------------------------------------------------------------------------------- decoding


def test_decode_accepts_exported_layout_and_transposed_variants():
    column = candidate(320, 320, 100, 200, 0.8, joints_at(300, 300))
    exported = raw_output(column, anchors=5)
    assert decode_output(exported).shape == (5, OUTPUT_ROWS)
    assert decode_output(exported[0]).shape == (5, OUTPUT_ROWS)
    assert decode_output(exported.transpose(0, 2, 1)).shape == (5, OUTPUT_ROWS)
    assert decode_output(exported[0].T).shape == (5, OUTPUT_ROWS)
    assert decode_output(exported)[0].tolist() == pytest.approx(column)


def test_decode_rejects_bad_shapes_and_dtypes():
    with pytest.raises(ValueError, match="batch"):
        decode_output(np.zeros((2, OUTPUT_ROWS, 10), dtype=np.float32))
    with pytest.raises(ValueError, match="rows"):
        decode_output(np.zeros((1, 55, 10), dtype=np.float32))
    with pytest.raises(ValueError, match="shape"):
        decode_output(np.zeros((OUTPUT_ROWS,), dtype=np.float32))
    with pytest.raises(ValueError, match="numeric"):
        decode_output(np.zeros((1, OUTPUT_ROWS, 3), dtype=object))


def test_decode_drops_candidates_with_non_finite_box_or_score():
    good = candidate(320, 320, 100, 200, 0.9, joints_at(300, 300))
    nan_box = candidate(np.nan, 320, 100, 200, 0.95, joints_at(300, 300))
    inf_score = candidate(320, 320, 100, 200, np.inf, joints_at(300, 300))
    people = detect_people(raw_output(good, nan_box, inf_score, anchors=3))
    assert len(people) == 1
    assert people[0][4] == pytest.approx(0.9)


def test_no_person_when_all_scores_below_threshold():
    low = candidate(320, 320, 100, 200, 0.3, joints_at(300, 300))
    geometry = letterbox_geometry(640, 640, SIZE)
    keypoints, info = select_person(raw_output(low), geometry, (640, 640), min_confidence=0.5)
    assert keypoints is None
    assert info["people"] == 0
    keypoints, info = select_person(raw_output(), geometry, (640, 640))
    assert keypoints is None and info["people"] == 0


def test_zero_size_boxes_are_ignored():
    degenerate = candidate(320, 320, 0, 0, 0.99, joints_at(300, 300))
    assert len(detect_people(raw_output(degenerate))) == 0


def test_nms_merges_duplicates_of_one_person():
    first = candidate(320, 320, 100, 200, 0.80, joints_at(300, 300))
    duplicate = candidate(322, 318, 102, 198, 0.85, joints_at(301, 299))  # same person, IoU ~ 0.95
    people = detect_people(raw_output(first, duplicate), iou_threshold=0.7)
    assert len(people) == 1
    assert people[0][4] == pytest.approx(0.85)  # the higher-scoring duplicate wins


def test_two_people_abstain_by_default_but_most_confident_is_available():
    left = candidate(160, 320, 100, 200, 0.80, joints_at(140, 250))
    right = candidate(480, 320, 100, 200, 0.70, joints_at(460, 250))
    geometry = letterbox_geometry(640, 640, SIZE)
    keypoints, info = select_person(raw_output(left, right), geometry, (640, 640))
    assert keypoints is None
    assert info["people"] == 2 and "abstain" in info["reason"]
    assert info["confidences"] == pytest.approx([0.8, 0.7])
    keypoints, info = select_person(
        raw_output(left, right), geometry, (640, 640), on_multiple="most_confident"
    )
    assert keypoints is not None and info["person_confidence"] == pytest.approx(0.8)
    assert keypoints[0][0] == pytest.approx(140 / 640)


def test_nms_keeps_order_and_handles_non_overlapping_boxes():
    boxes = np.array([[0, 0, 10, 10], [0, 0, 10, 10], [50, 50, 60, 60]], dtype=np.float32)
    scores = np.array([0.5, 0.9, 0.7], dtype=np.float32)
    assert nms(boxes, scores, 0.5) == [1, 2]


def test_keypoints_map_back_to_original_coordinates_on_non_square_input():
    # 1280x720: scale 0.5, top pad 140. Input pixel (320, 320) -> original (640, 360) -> (0.5, 0.5).
    width, height = 1280, 720
    geometry = letterbox_geometry(width, height, SIZE)
    joints = [(320.0, 320.0, 0.9)] * 17
    joints[1] = (0.0, 140.0, 0.7)  # original (0, 0): on the image corner
    joints[2] = (640.0, 500.0, 0.7)  # original (1280, 720): bottom-right corner, still inside
    joints[3] = (320.0, 100.0, 0.95)  # above the image: y original = -80 -> normalized < 0
    joints[4] = (700.0, 320.0, 1.7)  # right of the image, confidence over 1
    column = candidate(320, 320, 200, 300, 0.9, joints)
    keypoints, info = select_person(raw_output(column), geometry, (width, height))
    assert info["people"] == 1
    assert keypoints[0] == pytest.approx([0.5, 0.5, 0.9])
    assert keypoints[1] == pytest.approx([0.0, 0.0, 0.7])
    assert keypoints[2] == pytest.approx([1.0, 1.0, 0.7])
    # Off-image joints keep their coordinates for quality gating but carry zero confidence.
    assert keypoints[3][0] == pytest.approx(0.5)
    assert keypoints[3][1] == pytest.approx(-80 / 720)
    assert keypoints[3][2] == 0.0
    assert keypoints[4][0] == pytest.approx(1400 / 1280)
    assert keypoints[4][2] == 0.0
    assert check_keypoints(keypoints) is not None  # finite and confidence within [0, 1]


def test_keypoints_map_back_on_portrait_input():
    width, height = 480, 640  # scale 1.0, left pad 80
    geometry = letterbox_geometry(width, height, SIZE)
    joints = [(80.0 + 240.0, 320.0, 0.6)] * 17  # original (240, 320) -> (0.5, 0.5)
    column = candidate(320, 320, 200, 300, 0.9, joints)
    keypoints = person_keypoints(np.asarray(column, dtype=np.float32), geometry, (width, height))
    assert keypoints[0] == pytest.approx([0.5, 0.5, 0.6])


def test_keypoint_confidence_is_clamped_and_nan_joints_are_neutralized():
    geometry = letterbox_geometry(640, 640, SIZE)
    joints = [(320.0, 320.0, 0.5)] * 17
    joints[0] = (320.0, 320.0, -0.2)
    joints[1] = (320.0, 320.0, 1.5)
    joints[2] = (np.nan, 320.0, 0.9)
    joints[3] = (320.0, np.inf, 0.9)
    joints[4] = (320.0, 320.0, np.nan)
    column = candidate(320, 320, 200, 300, 0.9, joints)
    keypoints, _ = select_person(raw_output(column), geometry, (640, 640))
    assert keypoints[0][2] == 0.0
    assert keypoints[1][2] == 1.0
    assert keypoints[2] == [0.0, 0.0, 0.0]
    assert keypoints[3] == [0.0, 0.0, 0.0]
    assert keypoints[4] == [0.0, 0.0, 0.0]
    assert len(check_keypoints(keypoints)) == 17


# ------------------------------------------------------------------ model location and metadata


def test_resolve_model_path_reports_missing_artifact_without_downloading(tmp_path, monkeypatch):
    monkeypatch.delenv("SECONDHANDS_POSE_MODEL", raising=False)
    monkeypatch.chdir(tmp_path)
    with pytest.raises(FileNotFoundError) as error:
        resolve_model_path()
    message = str(error.value)
    assert DEFAULT_MODEL_PATH.as_posix() in message
    assert "smoke-yolo-pose-executorch" in message
    assert "SECONDHANDS_POSE_MODEL" in message
    assert not (tmp_path / "artifacts").exists()


def test_resolve_model_path_honours_environment_and_rejects_task_bundles(tmp_path, monkeypatch):
    pte = tmp_path / "custom_executorch_model" / "model.pte"
    pte.parent.mkdir()
    pte.write_bytes(b"not a real program")
    monkeypatch.setenv("SECONDHANDS_POSE_MODEL", str(pte))
    assert resolve_model_path() == pte
    task = tmp_path / "pose_landmarker_full.task"
    task.write_bytes(b"mediapipe")
    monkeypatch.setenv("SECONDHANDS_POSE_MODEL", str(task))
    with pytest.raises(ValueError, match="not a .pte"):
        resolve_model_path()
    assert resolve_model_path(pte) == pte


def test_model_name_follows_ultralytics_export_directory():
    assert model_name(Path("artifacts/yolo-pose/yolo11n-pose_executorch_model/model.pte")) == (
        "yolo11n-pose"
    )
    assert model_name(Path("somewhere/custom.pte")) == "custom"


def test_metadata_input_size_parses_flat_yaml(tmp_path):
    pte = tmp_path / "model.pte"
    pte.write_bytes(b"")
    assert metadata_input_size(pte) is None
    (tmp_path / "metadata.yaml").write_text("imgsz:\n- 416\n- 416\nstride: 32\n", encoding="utf-8")
    assert metadata_input_size(pte) == 416
    (tmp_path / "metadata.yaml").write_text("names:\n  0: person\nimgsz: [320, 320]\n")
    assert metadata_input_size(pte) == 320
    (tmp_path / "metadata.yaml").write_text("imgsz: [640, 480]\n")
    assert metadata_input_size(pte) is None  # non-square inputs are not supported here


def test_constructor_fails_clearly_without_runtime_or_artifact(tmp_path, monkeypatch):
    monkeypatch.delenv("SECONDHANDS_POSE_MODEL", raising=False)
    monkeypatch.chdir(tmp_path)
    with pytest.raises(FileNotFoundError):
        ExecuTorchPose()
    pte = tmp_path / "model.pte"
    pte.write_bytes(b"stub")
    with pytest.raises(ValueError, match="on_multiple"):
        ExecuTorchPose(pte, on_multiple="largest")
    try:
        import executorch  # noqa: F401
        import torch  # noqa: F401
    except ImportError:
        with pytest.raises(RuntimeError, match="torch"):
            ExecuTorchPose(pte)
    else:
        pytest.skip("runtime installed; the stub file is not a loadable program")


@pytest.mark.skipif(
    not os.environ.get("SECONDHANDS_TEST_PTE"), reason="requires an exported .pte and ExecuTorch"
)
def test_real_runtime_on_blank_frame():
    """Opt-in: SECONDHANDS_TEST_PTE points at an exported YOLO-pose .pte."""
    pose = ExecuTorchPose(os.environ["SECONDHANDS_TEST_PTE"])
    try:
        assert pose.runtime == RUNTIME
        assert pose.provenance["sha256"] and pose.provenance["xnnpack_delegate_found"]
        keypoints, inference_ms = pose.infer(np.zeros((480, 640, 3), dtype=np.uint8))
        assert keypoints is None and inference_ms > 0
        assert pose.last_result["people"] == 0
    finally:
        pose.close()
