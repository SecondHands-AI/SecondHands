import sys
import types

import pytest
from fastapi.testclient import TestClient

from secondhands.api.app import create_app
from secondhands.capture import camera as camera_module
from secondhands.capture import cameras


def test_labels_name_the_side_of_built_in_cameras():
    assert cameras.label_for("QC Front Camera", "Front") == "Front camera (built-in)"
    assert cameras.label_for("Rear", "Back") == "Back camera (built-in)"
    assert cameras.label_for("FaceTime HD Camera", built_in=True) == "FaceTime HD Camera (built-in)"
    assert cameras.label_for("Logitech C920") == "Logitech C920"


def test_list_is_indexed_in_order_and_never_empty(monkeypatch):
    monkeypatch.setattr(cameras.platform, "system", lambda: "Windows")
    monkeypatch.setattr(
        cameras,
        "_windows",
        lambda: [
            {"name": "QC Front Camera", "label": "Front camera (built-in)"},
            {"name": "USB Cam", "label": "USB Cam"},
        ],
    )
    listed = cameras.list_cameras(refresh=True)
    assert [(c["index"], c["label"]) for c in listed] == [
        (0, "Front camera (built-in)"),
        (1, "USB Cam"),
    ]

    def broken():
        raise RuntimeError("no powershell")

    monkeypatch.setattr(cameras, "_windows", broken)
    assert cameras.list_cameras(refresh=True) == [
        {"index": 0, "name": "", "label": "Camera 0", "preferred": True}
    ]


def test_cameras_endpoint(monkeypatch, tmp_path):
    monkeypatch.setattr(
        cameras,
        "list_cameras",
        lambda: [{"index": 0, "name": "x", "label": "Front camera (built-in)"}],
    )
    app = create_app(db_path=tmp_path / "db.sqlite", resources=False)
    with TestClient(app) as client:
        assert client.get("/api/cameras").json()[0]["label"] == "Front camera (built-in)"


def test_depth_sensors_are_hidden_and_the_built_in_camera_is_preferred(monkeypatch):
    monkeypatch.setattr(cameras.platform, "system", lambda: "Windows")
    monkeypatch.setattr(
        cameras,
        "_windows",
        lambda: [
            {"name": "Orbbec Femto Bolt RGB Camera", "label": "Orbbec Femto Bolt RGB Camera"},
            {"name": "QC Front Camera", "label": "Front camera (built-in)"},
            {"name": "Orbbec Femto Bolt Depth Camera", "label": "Orbbec Femto Bolt Depth Camera"},
            {"name": "Some IR Camera", "label": "Some IR Camera"},
        ],
    )
    listed = cameras.list_cameras(refresh=True)
    assert [(c["index"], c["preferred"]) for c in listed] == [(0, False), (1, True)]


class _FakeCapture:
    def __init__(self, frames):
        self.frames = frames
        self.released = False

    def isOpened(self):
        return True

    def read(self):
        return (self.frames.pop(0), "frame") if self.frames else (False, None)

    def release(self):
        self.released = True


def _fake_cv2(monkeypatch, capture):
    monkeypatch.setitem(
        sys.modules, "cv2", types.SimpleNamespace(VideoCapture=lambda index: capture)
    )


def test_a_camera_that_gives_no_picture_fails_at_open(monkeypatch):
    capture = _FakeCapture([])
    _fake_cv2(monkeypatch, capture)
    monkeypatch.setattr(camera_module, "FIRST_FRAME_S", 0.2)
    with pytest.raises(camera_module.CameraError, match="gave no picture"):
        camera_module.Camera(2).__enter__()
    assert capture.released


def test_a_camera_that_needs_a_moment_still_opens(monkeypatch):
    _fake_cv2(monkeypatch, _FakeCapture([False, False, True]))
    assert camera_module.Camera(0).__enter__() is not None
