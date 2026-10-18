"""Train the System 1 phase MLP on the rule-labelled windows and report held-out accuracy.

Reads `artifacts/phase-dataset/{X.npy, y.npy, meta.json}` from `make_dataset.py`. Three
models are trained: held out on each recording in turn (train on the other recording,
its augmentations, and the synthetic traces; validate on the un-augmented held-out
recording), and a final model on everything, which is what gets saved. The per-class
accuracy and confusion matrix of both held-out directions go to stdout and into
`phase_mlp_meta.json` beside `phase_mlp.pt` (a plain `state_dict`).

Run from the repository root with `just phase-train` (the `uv run` command is in the
justfile).
"""

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
from phase_model import PhaseMLP
from torch import nn

from secondhands.analysis.phase_features import CLASSES


def confusion(truth: np.ndarray, predicted: np.ndarray) -> np.ndarray:
    matrix = np.zeros((len(CLASSES), len(CLASSES)), dtype=np.int64)
    np.add.at(matrix, (truth, predicted), 1)
    return matrix


def within(truth: np.ndarray, predicted: np.ndarray, frames: int) -> float:
    """Share of predictions equal to the label of some frame within `frames` either side.

    Only meaningful for an un-augmented recording, whose windows are in frame order.
    """
    hits = 0
    for index, label in enumerate(predicted):
        low, high = max(index - frames, 0), min(index + frames + 1, len(truth))
        hits += label in truth[low:high]
    return hits / len(truth)


def report(name: str, truth: np.ndarray, predicted: np.ndarray, tolerance: int = 0) -> dict:
    matrix = confusion(truth, predicted)
    per_class = {
        CLASSES[k]: (round(float(matrix[k, k] / matrix[k].sum()), 3) if matrix[k].sum() else None)
        for k in range(len(CLASSES))
    }
    accuracy = float((truth == predicted).mean())
    print(f"\n{name}: accuracy {accuracy:.3f} on {len(truth)} windows")
    tolerant = within(truth, predicted, tolerance) if tolerance else None
    if tolerant is not None:
        print(f"within {tolerance} frames of a rule boundary: {tolerant:.3f}")
    print("per-class accuracy:", per_class)
    width = max(len(c) for c in CLASSES)
    print("confusion (rows truth, columns predicted):")
    print(" " * (width + 1) + " ".join(f"{c[:8]:>8}" for c in CLASSES))
    for k, row in enumerate(matrix):
        print(f"{CLASSES[k]:>{width}} " + " ".join(f"{v:>8}" for v in row))
    return {
        "windows": int(len(truth)),
        "accuracy": round(accuracy, 4),
        "within_frames": tolerance,
        "accuracy_within": round(tolerant, 4) if tolerant is not None else None,
        "per_class": per_class,
        "confusion": matrix.tolist(),
    }


def fit(X: torch.Tensor, y: torch.Tensor, epochs: int, seed: int, batch: int = 512) -> PhaseMLP:
    torch.manual_seed(seed)
    model = PhaseMLP()
    counts = torch.bincount(y, minlength=len(CLASSES)).double().clamp(min=1)
    weights = (1.0 / counts.sqrt()).float()
    weights = weights / weights.mean()
    loss_fn = nn.CrossEntropyLoss(weight=weights)
    optimizer = torch.optim.Adam(model.parameters(), lr=2e-3, weight_decay=1e-5)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, epochs)
    for _ in range(epochs):
        model.train()
        order = torch.randperm(len(X))
        for start in range(0, len(X), batch):
            index = order[start : start + batch]
            optimizer.zero_grad()
            noisy = X[index] + 0.02 * torch.randn_like(X[index])
            loss_fn(model(noisy), y[index]).backward()
            optimizer.step()
        scheduler.step()
    return model.eval()


def predict(model: PhaseMLP, X: torch.Tensor) -> np.ndarray:
    with torch.inference_mode():
        return model(X).argmax(dim=1).numpy()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=Path("artifacts/phase-dataset"))
    parser.add_argument("--out", type=Path, default=Path("artifacts/phase-classifier"))
    parser.add_argument("--epochs", type=int, default=60)
    parser.add_argument("--max-synthetic", type=int, default=30000)
    parser.add_argument("--real-repeat", type=int, default=4, help="Oversample recordings")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument(
        "--tolerance", type=int, default=6, help="Frames of slack at boundaries (6 = 100 ms)"
    )
    args = parser.parse_args(argv)
    torch.set_num_threads(max(1, torch.get_num_threads() // 2))

    meta = json.loads((args.dataset / "meta.json").read_text())
    X_all = torch.from_numpy(np.load(args.dataset / "X.npy"))
    y_all = torch.from_numpy(np.load(args.dataset / "y.npy"))
    splits = {name: np.arange(a, b) for name, (a, b) in meta["splits"].items()}
    rng = np.random.default_rng(args.seed)
    synthetic = splits["synthetic"]
    if len(synthetic) > args.max_synthetic:
        synthetic = np.sort(rng.choice(synthetic, args.max_synthetic, replace=False))
    recordings = [name for name in meta["recordings"]]
    if len(recordings) < 2:
        parser.error("Need two recordings for a held-out split")

    started = time.perf_counter()
    held_out = {}
    for test in recordings:
        train_parts = [synthetic]
        for name in recordings:
            if name != test:
                train_parts += [splits[name], splits[f"{name}-augmented"]] * args.real_repeat
        train = np.concatenate(train_parts)
        model = fit(X_all[train], y_all[train], args.epochs, args.seed)
        test_index = splits[test]
        held_out[test] = report(
            f"held out {test} (trained on the other recording plus synthetic)",
            y_all[test_index].numpy(),
            predict(model, X_all[test_index]),
            tolerance=args.tolerance,
        )

    everything = np.concatenate(
        [synthetic] + [splits[n] for n in splits if n != "synthetic"] * args.real_repeat
    )
    final = fit(X_all[everything], y_all[everything], args.epochs, args.seed)
    fit_report = report(
        "final model on its own training windows",
        y_all[everything].numpy(),
        predict(final, X_all[everything]),
    )
    elapsed = time.perf_counter() - started

    args.out.mkdir(parents=True, exist_ok=True)
    weights_path = args.out / "phase_mlp.pt"
    torch.save(final.state_dict(), weights_path)
    model_meta = {
        key: meta[key]
        for key in (
            "features",
            "classes",
            "window",
            "stride",
            "input_size",
            "invalid_frame",
            "normalisation",
            "fps",
            "labels",
            "augmentation",
        )
    }
    model_meta.update(
        {
            "model": "PhaseMLP 180-64-32-5, ReLU, logits",
            "parameters": sum(p.numel() for p in final.parameters()),
            "epochs": args.epochs,
            "training_windows": int(len(everything)),
            "held_out": held_out,
            "training_fit": {"accuracy": fit_report["accuracy"]},
            "train_seconds": round(elapsed, 1),
            "torch": torch.__version__,
            "state_dict": weights_path.name,
            "state_dict_bytes": weights_path.stat().st_size,
        }
    )
    (args.out / "phase_mlp_meta.json").write_text(json.dumps(model_meta, indent=2) + "\n")
    print(
        json.dumps(
            {
                "saved": str(weights_path),
                "bytes": weights_path.stat().st_size,
                "train_seconds": round(elapsed, 1),
                "held_out_accuracy": {k: v["accuracy"] for k, v in held_out.items()},
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
