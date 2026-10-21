"""Pack the analysis engine for the browser build: `ui/public/engine/secondhands.zip`.

The static GitHub Pages tracker (`docs/app/`) runs `secondhands.browser.service` under
Pyodide. This archive holds only the modules that service imports (standard library and
NumPy only: no FastAPI, OpenCV, PyTorch or ExecuTorch) and the phase classifier's weights
as NumPy arrays. `scripts/build_pages_app.sh` runs this before the Vite build, which copies
`ui/public/` into the site.
"""

import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "src"
MODULES = (
    "secondhands/__init__.py",
    "secondhands/analysis/*.py",
    "secondhands/api/__init__.py",
    "secondhands/api/observability.py",
    "secondhands/api/tracker_session.py",
    "secondhands/browser/*.py",
    "secondhands/perception/__init__.py",
    "secondhands/perception/base.py",
    "secondhands/perception/mediapipe_pose.py",
    "secondhands/perception/subject.py",
    "secondhands/storage/*.py",
)
EXCLUDE = {"__main__.py"}
DATA = ("models/phase_mlp/phase_mlp_weights.npz",)


def main(out: Path = ROOT / "ui/public/engine/secondhands.zip") -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    files = sorted(
        {path for pattern in MODULES for path in PACKAGE.glob(pattern) if path.name not in EXCLUDE}
    )
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(path, path.relative_to(PACKAGE).as_posix())
        for name in DATA:
            archive.write(ROOT / name, name)
    print(f"{out.relative_to(ROOT)}: {len(files)} modules, {out.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "ui/public/engine/secondhands.zip")
