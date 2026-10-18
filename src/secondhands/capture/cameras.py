"""Names for the cameras the service can open, so the UI can offer a list, not a number.

OpenCV opens cameras by index only. The operating system knows their names, so this
module asks it and pairs each name with the index in enumeration order: Media
Foundation's order on Windows (OpenCV's default backend there), AVFoundation's on
macOS, and `/dev/video*` on Linux. Built-in cameras get a plain label such as
"Front camera (built-in)". When the list cannot be read, one unnamed entry for index 0
is returned, so the UI always has something to start.
"""

import json
import platform
import re
import subprocess
import time
from pathlib import Path

CACHE_S = 15.0
# Depth and infrared sensors enumerate as video devices but give no colour picture.
NOT_COLOUR = re.compile(r"\b(depth|infrared|ir)\b", re.IGNORECASE)
_cache: tuple[float, list[dict]] | None = None

# WinRT's DeviceInformation lists video capture devices, with the enclosure panel
# (Front or Back) for built-in ones. PowerShell 5 needs the AsTask bridge to await it.
_WINDOWS_SCRIPT = r"""
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Devices.Enumeration.DeviceInformation, Windows.Devices.Enumeration, ContentType = WindowsRuntime]
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1
$op = [Windows.Devices.Enumeration.DeviceInformation]::FindAllAsync([Windows.Devices.Enumeration.DeviceClass]::VideoCapture)
$task = $asTask.MakeGenericMethod([Windows.Devices.Enumeration.DeviceInformationCollection]).Invoke($null, @($op))
$null = $task.Wait(5000)
$out = @()
foreach ($d in $task.Result) {
  $panel = if ($d.EnclosureLocation) { [string]$d.EnclosureLocation.Panel } else { "" }
  $out += [pscustomobject]@{ name = $d.Name; panel = $panel }
}
ConvertTo-Json -Compress -InputObject @($out)
"""  # noqa: E501


def label_for(name: str, panel: str = "", built_in: bool = False) -> str:
    """A short label: the side for built-in cameras, otherwise the device name."""
    panel = panel.lower()
    if panel == "front":
        return "Front camera (built-in)"
    if panel == "back":
        return "Back camera (built-in)"
    if built_in:
        return f"{name} (built-in)"
    return name or "Camera"


def _windows() -> list[dict]:
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", _WINDOWS_SCRIPT],
        capture_output=True,
        text=True,
        timeout=10,
        check=True,
    )
    devices = json.loads(result.stdout.strip() or "[]")
    return [
        {"name": d.get("name") or "", "label": label_for(d.get("name") or "", d.get("panel") or "")}
        for d in devices
    ]


def _macos() -> list[dict]:
    result = subprocess.run(
        ["system_profiler", "SPCameraDataType", "-json"],
        capture_output=True,
        text=True,
        timeout=10,
        check=True,
    )
    devices = json.loads(result.stdout).get("SPCameraDataType", [])
    cameras = []
    for d in devices:
        name = d.get("_name", "")
        built_in = "facetime" in name.lower() or "built-in" in name.lower()
        cameras.append({"name": name, "label": label_for(name, built_in=built_in)})
    return cameras


def _linux() -> list[dict]:
    cameras = []
    for node in sorted(Path("/sys/class/video4linux").glob("video*")):
        name = (node / "name").read_text().strip() if (node / "name").exists() else node.name
        cameras.append({"name": name, "label": label_for(name)})
    return cameras


def list_cameras(*, refresh: bool = False) -> list[dict]:
    """`[{index, name, label, preferred}]` in the order OpenCV numbers them; never empty.

    Depth and infrared sensors are left out (their indices are skipped, not renumbered).
    `preferred` marks the camera to start on: the built-in front camera when there is one,
    so plugging in another camera does not change the default.
    """
    global _cache
    now = time.monotonic()
    if not refresh and _cache and now - _cache[0] < CACHE_S:
        return _cache[1]
    system = platform.system()
    try:
        found = {"Windows": _windows, "Darwin": _macos, "Linux": _linux}.get(system, list)()
    except Exception:
        found = []
    cameras = [
        {"index": i, **camera}
        for i, camera in enumerate(found[:11])
        if not NOT_COLOUR.search(camera.get("name", ""))
    ]
    if not cameras:
        cameras = [{"index": 0, "name": "", "label": "Camera 0"}]
    preferred = next((c for c in cameras if c["label"].startswith("Front camera")), None)
    preferred = preferred or next((c for c in cameras if "(built-in)" in c["label"]), cameras[0])
    for camera in cameras:
        camera["preferred"] = camera is preferred
    _cache = (now, cameras)
    return cameras
