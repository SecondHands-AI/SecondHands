"""RTMPose SimCC decoding, crop tracking, and the native QNN stream transport.

The decoder and backend tests use a fake runner that returns SimCC tensors with known
argmax bins. The transport test starts a small Python process that speaks the same
binary protocol as `experiments/qnn/qnn_stream.cpp`. The real-NPU test runs only on the
laptop, when `SECONDHANDS_QNN_STREAM_EXE` and `SECONDHANDS_RTMPOSE_PTE` name existing files.
"""

import os
import sys
import textwrap
from pathlib import Path

import numpy as np
import pytest

from secondhands.perception.base import COCO_JOINTS, load_backend
from secondhands.perception.executorch_qnn_rtmpose import (
    DEFAULT_BOX,
    INPUT_ELEMENTS,
    PTE_ENV,
    SDK_ENV,
    STREAM_EXE_ENV,
    QnnRtmposeBackend,
    StreamRunner,
    split_outputs,
    stream_environment,
)
from secondhands.perception.rtmpose_decode import (
    INPUT_H,
    INPUT_W,
    SIMCC_X_BINS,
    SIMCC_Y_BINS,
    crop_box,
    decode_simcc,
    preprocess,
)

JOINTS = len(COCO_JOINTS)
FRAME = (640, 480)  # width, height


def simcc_pair(crop_points, score=0.9):
    """SimCC tensors whose argmax bins encode `crop_points` (17 x (x, y) in crop pixels)."""
    simcc_x = np.zeros((1, JOINTS, SIMCC_X_BINS), dtype=np.float32)
    simcc_y = np.zeros((1, JOINTS, SIMCC_Y_BINS), dtype=np.float32)
    scores = np.broadcast_to(np.asarray(score, dtype=np.float32), (JOINTS,))
    for j, ((x, y), s) in enumerate(zip(crop_points, scores, strict=True)):
        simcc_x[0, j, int(round(x * 2))] = s
        simcc_y[0, j, int(round(y * 2))] = s + 0.05  # min(max_x, max_y) picks the x score
    return simcc_x, simcc_y


class FakeRunner:
    """Returns queued SimCC pairs (flat, in the stream's output order) and records inputs."""

    def __init__(self):
        self.queue = []
        self.inputs = []
        self.closed = False

    def push(self, crop_points, score=0.9):
        self.queue.append(simcc_pair(crop_points, score))

    def run(self, inputs):
        self.inputs.append(np.array(inputs))
        simcc_x, simcc_y = self.queue.pop(0)
        return [simcc_x.reshape(-1), simcc_y.reshape(-1)], 0.8

    def close(self):
        self.closed = True


def frame(width=FRAME[0], height=FRAME[1]):
    rng = np.random.default_rng(0)
    return rng.integers(0, 255, (height, width, 3), dtype=np.uint8)


def default_crop(width=FRAME[0], height=FRAME[1]):
    x0, y0, x1, y1 = DEFAULT_BOX
    return crop_box((x0 * width, y0 * height, x1 * width, y1 * height))


def test_crop_box_pads_and_fixes_aspect():
    center, scale = crop_box((220.0, 408.0, 344.0, 860.0))
    assert center.tolist() == [282.0, 634.0]
    assert scale[1] == pytest.approx(452 * 1.25)
    assert scale[0] / scale[1] == pytest.approx(INPUT_W / INPUT_H)
    # A wide box grows in height instead.
    _, wide = crop_box((0.0, 0.0, 300.0, 100.0))
    assert wide[0] == pytest.approx(375.0) and wide[1] == pytest.approx(500.0)


def test_preprocess_shape_and_normalization():
    center, scale = default_crop()
    tensor = preprocess(frame(), center, scale)
    assert tensor.shape == (1, 3, INPUT_H, INPUT_W) and tensor.dtype == np.float32
    assert tensor.size == INPUT_ELEMENTS
    # Outside the frame the warp pads with black, so check a crop that lies inside it.
    inside_center, inside_scale = crop_box((250.0, 120.0, 390.0, 300.0))
    grey = np.full((480, 640, 3), (124, 116, 104), dtype=np.uint8)  # about the mean
    assert np.abs(preprocess(grey, inside_center, inside_scale)).max() < 0.05


def test_decode_simcc_maps_argmax_to_image_pixels():
    center, scale = default_crop()
    points = [(96.0, 128.0)] * JOINTS  # the centre of the crop
    points[0] = (0.0, 0.0)  # top-left corner of the crop
    simcc_x, simcc_y = simcc_pair(points, score=0.7)
    crop_xy, image_xy, scores = decode_simcc(simcc_x, simcc_y, center, scale)
    assert crop_xy[1].tolist() == [96.0, 128.0]
    assert image_xy[1].tolist() == pytest.approx([320.0, 240.0])
    assert image_xy[0].tolist() == pytest.approx((center - scale / 2).tolist())
    assert scores.tolist() == pytest.approx([0.7] * JOINTS)


def test_split_outputs_identifies_tensors_by_size_in_any_order():
    simcc_x, simcc_y = simcc_pair([(1.0, 2.0)] * JOINTS)
    x, y = split_outputs([simcc_y.reshape(-1), simcc_x.reshape(-1)])
    assert x.shape == (1, JOINTS, SIMCC_X_BINS) and y.shape == (1, JOINTS, SIMCC_Y_BINS)
    with pytest.raises(ValueError, match="SimCC"):
        split_outputs([np.zeros(10, dtype=np.float32)])


def test_backend_decodes_into_the_full_frame_from_the_default_box():
    runner = FakeRunner()
    runner.push([(96.0, 128.0)] * JOINTS)
    backend = QnnRtmposeBackend(runner=runner)
    result = backend.infer(frame())
    assert result is not None
    assert result.runtime == "executorch-qnn-htp" and result.model == "rtmpose-s"
    assert result.image_size == FRAME and result.candidates == 1 and result.lock == "acquired"
    assert result.inference_ms >= 0 and backend.last_native_ms == 0.8
    assert result.joint("nose")[:2] == pytest.approx((0.5, 0.5))
    assert result.person_confidence == pytest.approx(0.9)
    assert result.box == pytest.approx((0.125, 0.0, 0.875, 1.0))  # the padded default crop
    assert runner.inputs[0].shape == (1, 3, INPUT_H, INPUT_W)


def test_backend_recentres_the_crop_on_the_previous_joints():
    runner = FakeRunner()
    # Joints spread over crop x 48..144 and y 64..128 of the default crop (centre (320, 240),
    # scale (480, 640)): image x 200..440 and y 80..240.
    spread = [(48.0, 64.0), (144.0, 128.0)] + [(96.0, 96.0)] * (JOINTS - 2)
    runner.push(spread)
    runner.push([(96.0, 128.0)] * JOINTS)  # the centre of whatever crop is used next
    backend = QnnRtmposeBackend(runner=runner)
    first = backend.infer(frame())
    assert backend.box == pytest.approx((200 / 640, 80 / 480, 440 / 640, 240 / 480))
    second = backend.infer(frame())
    assert second.lock == "held"
    # The new crop is the extent padded by 1.25 with the aspect fix: centre (320, 160),
    # scale (300, 400); its centre lands at normalized (0.5, 1/3), not the frame centre.
    expected_center, expected_scale = crop_box((200.0, 80.0, 440.0, 240.0))
    assert expected_center.tolist() == [320.0, 160.0]
    assert expected_scale.tolist() == [300.0, 400.0]
    assert second.joint("nose")[:2] == pytest.approx((0.5, 1 / 3))
    assert second.box == pytest.approx((170 / 640, 0.0, 470 / 640, 360 / 480))
    assert first.box != second.box


def test_backend_falls_back_to_the_default_box_after_low_scores():
    runner = FakeRunner()
    spread = [(48.0, 64.0), (144.0, 128.0)] + [(96.0, 96.0)] * (JOINTS - 2)
    runner.push(spread)
    for _ in range(11):
        runner.push([(96.0, 128.0)] * JOINTS, score=0.1)
    runner.push([(96.0, 128.0)] * JOINTS)
    backend = QnnRtmposeBackend(runner=runner, lost_frames=10)
    assert backend.infer(frame()) is not None
    tracked = backend.box
    for i in range(10):
        assert backend.infer(frame()) is None
        assert backend.box == tracked, f"crop dropped too early at miss {i + 1}"
    assert backend.infer(frame()) is None
    assert backend.box is None
    recovered = backend.infer(frame())
    assert recovered.lock == "reacquired"
    assert recovered.joint("nose")[:2] == pytest.approx((0.5, 0.5))  # decoded in the default crop
    assert recovered.box == pytest.approx((0.125, 0.0, 0.875, 1.0))


def test_backend_uses_the_roi_as_its_default_box():
    runner = FakeRunner()
    runner.push([(96.0, 128.0)] * JOINTS)
    backend = QnnRtmposeBackend(runner=runner, roi=(0.5, 0.0, 1.0, 1.0))
    result = backend.infer(frame())
    center, _ = crop_box((320.0, 0.0, 640.0, 480.0))
    assert result.joint("nose")[:2] == pytest.approx((center[0] / 640, center[1] / 480))
    with pytest.raises(ValueError, match="roi"):
        QnnRtmposeBackend(runner=FakeRunner(), roi=(0.9, 0.0, 0.1, 1.0))


def test_backend_close_stops_the_runner_and_registry_knows_the_name():
    runner = FakeRunner()
    backend = load_backend("executorch-qnn-rtmpose", runner=runner, lost_frames=3, lock_iou=0.5)
    backend.close()
    assert runner.closed
    with pytest.raises(RuntimeError, match="closed"):
        backend.infer(frame())


def test_backend_reports_missing_files(tmp_path, monkeypatch):
    monkeypatch.delenv(PTE_ENV, raising=False)
    monkeypatch.delenv(STREAM_EXE_ENV, raising=False)
    with pytest.raises(FileNotFoundError, match=PTE_ENV):
        QnnRtmposeBackend(pte_path=tmp_path / "missing.pte")
    pte = tmp_path / "model.pte"
    pte.write_bytes(b"")
    with pytest.raises(FileNotFoundError, match=STREAM_EXE_ENV):
        QnnRtmposeBackend(pte_path=pte, stream_exe=tmp_path / "missing.exe")
    with pytest.raises(FileNotFoundError, match=SDK_ENV):
        QnnRtmposeBackend(pte_path=pte, stream_exe=pte, sdk_root=tmp_path / "no-sdk")


def test_stream_environment_adds_sdk_and_exe_folders():
    env = stream_environment(Path("sdk"), Path("bin"))
    first, second = env["PATH"].split(os.pathsep)[:2]
    assert first == str(Path("sdk") / "lib" / "aarch64-windows-msvc") and second == "bin"
    assert env["ADSP_LIBRARY_PATH"] == str(Path("sdk") / "lib" / "hexagon-v73" / "unsigned")
    assert env["QNN_SDK_ROOT"] == "sdk"


FAKE_STREAM = textwrap.dedent(
    """
    import struct, sys
    import numpy as np
    out, inp = sys.stdout.buffer, sys.stdin.buffer
    total = 3 * 256 * 192
    sys.stderr.write("fake stream loaded " + sys.argv[1] + "\\n")
    out.write(struct.pack("<II", 0x5348514E, total)); out.flush()
    while True:
        head = inp.read(4)
        if not head:
            break
        (supplied,) = struct.unpack("<I", head)
        assert supplied == total
        data = np.frombuffer(inp.read(4 * total), dtype="<f4")
        x = np.zeros((17, 384), dtype="<f4"); x[:, 10] = 0.9
        y = np.zeros((17, 512), dtype="<f4"); y[:, 20] = 0.8
        checksum = np.array([data.sum()], dtype="<f4")
        out.write(struct.pack("<I", 3))
        for tensor in (x, y, checksum):
            out.write(struct.pack("<I", tensor.size)); out.write(tensor.tobytes())
        out.write(struct.pack("<d", 0.8)); out.flush()
    """
)


def test_stream_runner_speaks_the_binary_protocol(tmp_path):
    script = tmp_path / "fake_stream.py"
    script.write_text(FAKE_STREAM)
    log = tmp_path / "stream.log"
    runner = StreamRunner([sys.executable, script, "model.pte"], cwd=tmp_path, log_path=log)
    assert runner.input_elements == INPUT_ELEMENTS
    inputs = np.arange(INPUT_ELEMENTS, dtype=np.float32).reshape(1, 3, INPUT_H, INPUT_W) / 1000
    outputs, milliseconds = runner.run(inputs)
    assert milliseconds == 0.8 and len(outputs) == 3
    assert outputs[2][0] == pytest.approx(np.float32(inputs.sum()), rel=1e-5)
    simcc_x, simcc_y = split_outputs(outputs[:2])
    assert simcc_x[0].argmax(axis=1).tolist() == [10] * JOINTS
    assert simcc_y[0].argmax(axis=1).tolist() == [20] * JOINTS
    with pytest.raises(ValueError, match="floats"):
        runner.run(np.zeros(5, dtype=np.float32))
    runner.close()
    assert runner.exit_code == 0
    assert "fake stream loaded model.pte" in log.read_text()


def test_stream_runner_rejects_a_bad_header(tmp_path):
    script = tmp_path / "bad.py"
    script.write_text("import sys; sys.stdout.buffer.write(b'nope' + bytes(4)); sys.stdout.flush()")
    with pytest.raises(RuntimeError, match="header"):
        StreamRunner([sys.executable, script], log_path=tmp_path / "bad.log")
    script.write_text("import sys; sys.exit(4)")
    # Windows can report the closed pipe before the exit code is collected, so accept
    # either the exit-code message or the header message for an early exit.
    with pytest.raises(RuntimeError, match="exit code 4|header"):
        StreamRunner([sys.executable, script], log_path=tmp_path / "bad.log")


def _npu_available():
    exe, pte = os.environ.get(STREAM_EXE_ENV), os.environ.get(PTE_ENV)
    return bool(exe and pte and Path(exe).is_file() and Path(pte).is_file())


@pytest.mark.skipif(not _npu_available(), reason="requires the QNN stream process and .pte")
def test_backend_runs_on_the_npu():
    with load_backend("executorch-qnn-rtmpose") as backend:
        for _ in range(3):
            result = backend.infer(frame())
        assert result is None or result.inference_ms > 0
        assert backend.last_native_ms > 0
