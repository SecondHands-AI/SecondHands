"""Export the trained phase MLP to an XNNPACK `.pte` and check it against PyTorch.

Follows `experiments/executorch_cpu_smoke.py`: `torch.export`, `to_edge_transform_and_lower`
with the XNNPACK partitioner, then the ExecuTorch Python runtime. Twenty windows from the
dataset (or random ones when the dataset is absent) are compared with the PyTorch
forward pass and the median forward time of the runtime is recorded. The result goes to
stdout and to `xnnpack-check.json` beside the `.pte`.

Run from the repository root with `just phase-export-xnnpack` (the `uv run` command is in the
justfile).
"""

import argparse
import json
import platform
import sys
from importlib.metadata import version
from pathlib import Path
from statistics import median
from time import perf_counter

import numpy as np
import torch
from executorch.backends.xnnpack.partition.xnnpack_partitioner import XnnpackPartitioner
from executorch.exir import to_edge_transform_and_lower
from executorch.runtime import Runtime
from phase_model import IN_FEATURES, PhaseMLP


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--weights",
        type=Path,
        default=None,
        help="State dict (default: artifacts/phase-classifier/phase_mlp.pt from phase-train, "
        "else the committed models/phase_mlp/phase_mlp.pt)",
    )
    parser.add_argument("--dataset", type=Path, default=Path("artifacts/phase-dataset/X.npy"))
    parser.add_argument(
        "--output", type=Path, default=Path("artifacts/phase-classifier/phase_mlp_xnnpack.pte")
    )
    parser.add_argument("--windows", type=int, default=20)
    parser.add_argument("--repeats", type=int, default=20, help="Timing passes per window")
    args = parser.parse_args(argv)
    if args.weights is None:
        trained = Path("artifacts/phase-classifier/phase_mlp.pt")
        args.weights = trained if trained.is_file() else Path("models/phase_mlp/phase_mlp.pt")

    torch.manual_seed(0)
    torch.set_num_threads(1)
    model = PhaseMLP().eval()
    if args.weights.is_file():
        model.load_state_dict(torch.load(args.weights, map_location="cpu", weights_only=True))
        weights = str(args.weights)
    else:
        weights = "untrained (no state_dict found)"
    if args.dataset.is_file():
        X = np.load(args.dataset, mmap_mode="r")
        picks = np.linspace(0, len(X) - 1, args.windows).astype(int)
        samples = [torch.from_numpy(np.array(X[i], dtype=np.float32)).reshape(1, -1) for i in picks]
        source = str(args.dataset)
    else:
        samples = [torch.rand(1, IN_FEATURES) for _ in range(args.windows)]
        source = "random"

    program = to_edge_transform_and_lower(
        torch.export.export(model, (samples[0],)), partitioner=[XnnpackPartitioner()]
    ).to_executorch()
    delegates = [d.id for d in program.executorch_program.execution_plan[0].delegates]
    if "XnnpackBackend" not in delegates:
        raise RuntimeError(f"No XNNPACK delegate in exported program: {delegates}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(program.buffer)

    method = Runtime.get().load_program(str(args.output)).load_method("forward")
    max_error = 0.0
    timings = []
    with torch.inference_mode():
        for sample in samples:
            expected = model(sample)
            actual = method.execute([sample])[0]
            max_error = max(max_error, (actual - expected).abs().max().item())
            if actual.argmax().item() != expected.argmax().item():
                raise RuntimeError("Argmax differs between ExecuTorch and PyTorch")
            for _ in range(args.repeats):
                start = perf_counter()
                method.execute([sample])
                timings.append((perf_counter() - start) * 1000)
    if max_error > 1e-3:
        raise RuntimeError(f"Max absolute error {max_error} exceeds 1e-3")

    result = {
        "status": "passed",
        "platform": f"{platform.system()} {platform.machine()}",
        "executorch": version("executorch"),
        "torch": version("torch"),
        "weights": weights,
        "windows": source,
        "backend": delegates,
        "samples_checked": len(samples),
        "max_absolute_error": max_error,
        "median_forward_ms": round(median(timings), 4),
        "artifact": args.output.as_posix(),
        "artifact_bytes": args.output.stat().st_size,
    }
    (args.output.parent / "xnnpack-check.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
