from fastapi.testclient import TestClient

from secondhands.api.app import create_app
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
    assert cameras.list_cameras(refresh=True) == [{"index": 0, "name": "", "label": "Camera 0"}]


def test_cameras_endpoint(monkeypatch, tmp_path):
    monkeypatch.setattr(
        cameras,
        "list_cameras",
        lambda: [{"index": 0, "name": "x", "label": "Front camera (built-in)"}],
    )
    app = create_app(db_path=tmp_path / "db.sqlite", resources=False)
    with TestClient(app) as client:
        assert client.get("/api/cameras").json()[0]["label"] == "Front camera (built-in)"
