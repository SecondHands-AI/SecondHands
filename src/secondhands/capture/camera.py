"""Local camera acquisition, independent of the recognition models."""

import time

# How long a camera may take to deliver its first frame before it counts as unusable.
FIRST_FRAME_S = 3.0


class CameraError(RuntimeError):
    """The camera cannot be opened, or opens but gives no picture."""


class Camera:
    def __init__(self, index: int = 0):
        self.index = index
        self._device = None

    def __enter__(self):
        import cv2

        self._device = cv2.VideoCapture(self.index)
        if not self._device.isOpened():
            self._device.release()
            raise CameraError(f"Cannot open camera {self.index}; check OS camera permission")
        # Some devices open but never deliver colour frames: a depth or infrared sensor,
        # or a camera another program holds. Fail here, clearly, rather than mid-session.
        deadline = time.monotonic() + FIRST_FRAME_S
        while True:
            ok, _ = self._device.read()
            if ok:
                return self
            if time.monotonic() >= deadline:
                self._device.release()
                raise CameraError(f"Camera {self.index} opened but gave no picture")
            time.sleep(0.1)

    def read(self):
        """Return unmirrored RGB pixels."""
        import cv2

        ok, bgr = self._device.read()
        if not ok:
            raise RuntimeError("Cannot read a camera frame")
        return cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)

    def __exit__(self, *args):
        self._device.release()
