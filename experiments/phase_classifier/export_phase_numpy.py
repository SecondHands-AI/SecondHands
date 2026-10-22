"""Export the trained phase MLP's weights as a NumPy `.npz` for runtimes without ExecuTorch.

The browser build of the tracker runs the analysis engine under Pyodide, where neither
PyTorch nor ExecuTorch is available; `secondhands.analysis.phase_classifier.NumpyPhaseClassifier`
reads this file and computes the same 180 -> 64 -> 32 -> 5 forward pass in NumPy.

Usage: `uv run --extra train python experiments/phase_classifier/export_phase_numpy.py`
(reads `models/phase_mlp/phase_mlp.pt`, writes `models/phase_mlp/phase_mlp_weights.npz`,
and checks the NumPy logits against PyTorch on random windows).
"""

import argparse
import sys
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).parent))
from phase_model import PhaseMLP  # noqa: E402

from secondhands.analysis.phase_classifier import NumpyPhaseClassifier  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--weights", type=Path, default=Path("models/phase_mlp/phase_mlp.pt"))
    parser.add_argument("--out", type=Path, default=Path("models/phase_mlp/phase_mlp_weights.npz"))
    args = parser.parse_args()
    model = PhaseMLP()
    model.load_state_dict(torch.load(args.weights, map_location="cpu"))
    model.eval()
    arrays = {
        name.replace(".", "_"): tensor.detach().numpy().astype(np.float32)
        for name, tensor in model.state_dict().items()
    }
    np.savez(args.out, **arrays)
    classifier = NumpyPhaseClassifier(args.out)
    windows = np.random.default_rng(0).normal(size=(64, 180)).astype(np.float32)
    with torch.no_grad():
        expected = model(torch.from_numpy(windows)).numpy()
    actual = np.stack([classifier.logits(window) for window in windows])
    error = float(np.abs(actual - expected).max())
    print(f"wrote {args.out}; max |numpy - torch| logit difference {error:.2e}")
    if error > 1e-4:
        raise SystemExit("NumPy forward pass does not match PyTorch")


if __name__ == "__main__":
    main()
