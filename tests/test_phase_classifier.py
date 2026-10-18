"""Feature windows, the phase MLP, and the runtime adapter without a model file."""

import sys
from pathlib import Path

import numpy as np
import pytest

from secondhands.analysis.phase_classifier import (
    PhaseClassifier,
    QnnPhaseClassifier,
    agreement_with_rules,
    softmax,
)
from secondhands.analysis.phase_features import (
    CLASSES,
    FEATURES,
    INVALID_FRAME,
    WINDOW,
    WINDOW_SIZE,
    PhaseWindowBuilder,
    WindowNormalizer,
    flatten_window,
    frame_features,
)
from secondhands.perception.base import COCO_JOINTS, Keypoints

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments" / "phase_classifier"))

IMAGE = (640, 480)
FRAME_MS = 1000 / 60


def frontal_pose(drop: float, hip_y: float = 0.5, confidence: float = 0.9) -> Keypoints:
    joints = {name: (0.5, hip_y - 0.3, confidence) for name in COCO_JOINTS}
    joints["left_shoulder"] = (0.45, hip_y - 0.2, confidence)
    joints["right_shoulder"] = (0.55, hip_y - 0.2, confidence)
    joints["left_hip"] = (0.46, hip_y, confidence)
    joints["right_hip"] = (0.54, hip_y, confidence)
    knee_y = hip_y + drop * 0.2
    joints["left_knee"] = (0.45, knee_y, confidence)
    joints["right_knee"] = (0.55, knee_y, confidence)
    joints["left_ankle"] = (0.45, min(knee_y + 0.2, 1.0), confidence)
    joints["right_ankle"] = (0.55, min(knee_y + 0.2, 1.0), confidence)
    return Keypoints(
        tuple(joints[name] for name in COCO_JOINTS), IMAGE, 5.0, "test", "synthetic", 0.95
    )


def test_frame_features_and_invalid_frames():
    raw = frame_features(frontal_pose(1.0))
    assert raw is not None and len(raw) == len(FEATURES)
    assert raw[FEATURES.index("leg_drop")] == pytest.approx(1.0)
    assert raw[FEATURES.index("torso")] == pytest.approx(0.2)
    assert frame_features(None) is None
    assert frame_features(frontal_pose(1.0, confidence=0.1)) is None


def test_window_shape_and_padding_repeat_the_first_frame():
    builder = PhaseWindowBuilder(stride=2)
    first = builder.push(frontal_pose(0.3), 0.0)
    assert first.shape == (WINDOW_SIZE,) and first.dtype == np.float32
    frames = first.reshape(WINDOW, len(FEATURES))
    assert np.allclose(frames, frames[0])  # one frame, repeated to fill the window
    for index in range(1, 10):
        vector = builder.push(frontal_pose(0.3), index * FRAME_MS)
    frames = vector.reshape(WINDOW, len(FEATURES))
    # Ten frames at stride 2 give five samples; the earlier 25 slots repeat the first.
    assert np.allclose(frames[:25], frames[0])
    assert builder.valid
    vector = builder.push(None, 10 * FRAME_MS)
    assert not builder.valid
    assert tuple(vector.reshape(WINDOW, len(FEATURES))[-1]) == INVALID_FRAME
    assert flatten_window([(1.0,) * len(FEATURES)]).shape == (WINDOW_SIZE,)
    with pytest.raises(ValueError):
        flatten_window([])


def test_normaliser_maps_seated_to_zero_and_standing_to_one():
    normalizer = WindowNormalizer()
    builder = PhaseWindowBuilder(stride=1, normalizer=normalizer, smoothing_ms=0.0)
    for index in range(5):
        builder.push(frontal_pose(0.3, hip_y=0.6), index * FRAME_MS)
    for index in range(5, 10):
        vector = builder.push(frontal_pose(1.1, hip_y=0.4), index * FRAME_MS)
    assert normalizer.calibrated
    last = vector.reshape(WINDOW, len(FEATURES))[-1]
    assert last[FEATURES.index("leg_drop")] == pytest.approx(1.0)
    assert last[FEATURES.index("torso")] == pytest.approx(1.0)
    assert last[FEATURES.index("knee_y")] == pytest.approx(1.1)  # thigh in torso units
    seated = vector.reshape(WINDOW, len(FEATURES))[-6]
    assert seated[FEATURES.index("leg_drop")] == pytest.approx(0.0)
    assert seated[FEATURES.index("knee_y")] == pytest.approx(0.3)
    assert last[FEATURES.index("hip_y")] > seated[FEATURES.index("hip_y")]


def test_phase_mlp_forward_shape_is_fixed():
    torch = pytest.importorskip("torch")
    from phase_model import PhaseMLP

    model = PhaseMLP().eval()
    with torch.inference_mode():
        out = model(torch.rand(1, WINDOW_SIZE))
    assert out.shape == (1, len(CLASSES))
    assert sum(p.numel() for p in model.parameters()) < 20_000


def test_adapter_skips_cleanly_without_a_model(tmp_path):
    for path in (None, tmp_path / "missing.pte"):
        classifier = PhaseClassifier(path)
        assert not classifier.available
        assert classifier.predict(np.zeros(WINDOW_SIZE, dtype=np.float32)) is None
        assert classifier.median_ms is None
    frames = [(index * FRAME_MS, frontal_pose(0.3)) for index in range(5)]
    assert agreement_with_rules(frames, PhaseClassifier(None)) is None
    probabilities = softmax(np.array([1.0, 2.0, 3.0, 4.0, 5.0]))
    assert probabilities.sum() == pytest.approx(1.0) and probabilities.argmax() == 4


class FakeStreamRunner:
    """Speaks like `StreamRunner`: one 1 x 5 logits output and a native time per call."""

    def __init__(self, logits):
        self.logits = np.asarray(logits, dtype=np.float32)
        self.inputs = []
        self.closed = False

    def run(self, inputs):
        self.inputs.append(np.array(inputs))
        return [self.logits.copy()], 0.42

    def close(self):
        self.closed = True


def test_qnn_classifier_softmaxes_the_stream_logits():
    runner = FakeStreamRunner([0.0, 0.0, 6.0, 0.0, 0.0])
    classifier = QnnPhaseClassifier(runner=runner)
    assert classifier.available and classifier.runtime == "executorch-qnn-htp"
    assert classifier.model == "phase-mlp"
    label, probabilities = classifier.predict(np.zeros(WINDOW_SIZE, dtype=np.float32))
    assert label == "standing" and probabilities[2] > 0.9
    assert sum(probabilities) == pytest.approx(1.0, abs=1e-3)
    assert runner.inputs[0].shape == (1, WINDOW_SIZE) and runner.inputs[0].dtype == np.float32
    assert classifier.median_ms == 0.42
    with pytest.raises(ValueError):
        classifier.predict(np.zeros(10, dtype=np.float32))
    classifier.close()
    assert runner.closed and classifier.predict(np.zeros(WINDOW_SIZE)) is None


def test_qnn_classifier_rejects_a_wrong_output_size():
    classifier = QnnPhaseClassifier(runner=FakeStreamRunner([0.0, 1.0]))
    with pytest.raises(ValueError, match="5 logits"):
        classifier.predict(np.zeros(WINDOW_SIZE, dtype=np.float32))


def test_qnn_classifier_reports_missing_files(tmp_path, monkeypatch):
    monkeypatch.setenv("SECONDHANDS_PHASE_PTE", str(tmp_path / "phase_qnn.pte"))
    with pytest.raises(FileNotFoundError, match="SECONDHANDS_PHASE_PTE"):
        QnnPhaseClassifier()
    (tmp_path / "phase_qnn.pte").write_bytes(b"pte")
    monkeypatch.setenv("SECONDHANDS_QNN_STREAM_EXE", str(tmp_path / "missing.exe"))
    with pytest.raises(FileNotFoundError, match="SECONDHANDS_QNN_STREAM_EXE"):
        QnnPhaseClassifier()


def test_dataset_builder_reads_live_traces_at_their_own_rate(tmp_path):
    import json
    import sys
    from pathlib import Path

    sys.path.insert(
        0, str(Path(__file__).resolve().parents[1] / "experiments" / "phase_classifier")
    )
    import make_dataset

    joints = {"keypoints": [[0.5, 0.5, 0.9]] * 17, "image_size": [640, 480]}
    lines = [{"captured_ms": i * 100, "arming": "waiting", **joints} for i in range(5)]
    lines += [{"captured_ms": 500 + i * 100, **joints} for i in range(20)]
    lines.append({"captured_ms": 2600, "keypoints": None})
    trace = tmp_path / "session.jsonl"
    trace.write_text("\n".join(json.dumps(line) for line in lines))
    frames, fps = make_dataset.load_trace(trace)
    assert len(frames) == 21 and frames[-1] is None  # countdown frames dropped
    assert round(fps) == 10
