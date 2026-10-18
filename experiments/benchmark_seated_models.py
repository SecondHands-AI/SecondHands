"""Run cached models on a fixed photo set, saving each observation immediately.

Run with a JSON catalog, input directory and existing model repository. Each
model gets a fresh process; setup, one warm-up and ten measured calls are distinct.
This measures emitted output and wall time, not ground-truth accuracy.
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import importlib
import importlib.metadata
import json
import os
import platform
import subprocess
import time
import traceback
from datetime import UTC, datetime
from pathlib import Path

PARTS = ("face", "hands", "knees", "legs")
TERMINAL_STATES = {
    "complete",
    "load_error",
    "missing_checkpoint",
    "resource_limited",
    "worker_error",
    "process_error",
    "timeout",
}


def now():
    return datetime.now(UTC).isoformat()


def save(path, value):
    path = Path(path)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False), encoding="utf-8")
    temporary.replace(path)


def memory():
    if os.name != "nt":
        return {}

    class MemoryStatus(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
            (key, ctypes.c_ulonglong)
            for key in (
                "total",
                "available",
                "page_total",
                "page_available",
                "virtual_total",
                "virtual_available",
                "extended",
            )
        ]

    status = MemoryStatus()
    status.length = ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return {}
    return {"physical_total_bytes": status.total, "physical_available_bytes": status.available}


def failure(spec, image, status, message, *, stage=None):
    result = {
        "model_id": spec["id"],
        "image_id": image["id"],
        "status": status,
        "duration_ms": None,
        "error": message,
        "features": {part: {"status": status, "count": None} for part in PARTS},
    }
    if stage:
        result["failure_stage"] = stage
    return result


def fill_missing(record, spec, images, status, message, *, stage):
    """Keep collected observations and add dispositions only for missing images."""
    results = record.setdefault("results", [])
    observed = {result.get("image_id") for result in results}
    for image in images:
        if image["id"] not in observed:
            results.append(failure(spec, image, status, message, stage=stage))


def finalize_process_record(destination, spec, images, outcome):
    """Turn a dead or timed-out worker's last atomic snapshot into a terminal record."""
    record = {"model": spec, "started_at": now(), "results": []}
    if destination.exists():
        contents = destination.read_text(encoding="utf-8")
        try:
            record = json.loads(contents)
        except json.JSONDecodeError:
            destination.with_suffix(".invalid-record.txt").write_text(contents, encoding="utf-8")
            record["record_read_error"] = "Invalid worker JSON preserved in a separate text file."
    expected = {image["id"] for image in images}
    observed = {result.get("image_id") for result in record.get("results", [])}
    complete = (
        record.get("state") in TERMINAL_STATES
        and observed == expected
        and len(record.get("results", [])) == len(images)
    )
    if "timeout_seconds" in outcome:
        state = "timeout"
        message = f"Worker exceeded its {outcome['timeout_seconds']}-second process timeout."
    elif outcome.get("exit_code", 0) != 0 or outcome.get("launch_error"):
        state = "process_error"
        message = outcome.get("launch_error") or f"Worker exited with code {outcome['exit_code']}."
    elif not complete:
        state = "process_error"
        message = "Worker exited without a terminal record containing all image dispositions."
    else:
        return
    record.update(state=state, error=message, process_outcome=outcome, finished_at=now())
    fill_missing(record, spec, images, "not_run", message, stage=state)
    save(destination, record)


def worker(args, spec, images):
    destination = args.output / (spec["id"] + ".json")
    record = {
        "model": spec,
        "started_at": now(),
        "state": "loading",
        "results": [],
        "environment": {
            "python": platform.python_version(),
            "process_architecture": platform.machine(),
            **memory(),
        },
    }
    save(destination, record)
    if spec.get("missing_reason"):
        record["state"] = "missing_checkpoint"
        record["results"] = [failure(spec, im, "not_run", spec["missing_reason"]) for im in images]
        record["finished_at"] = now()
        save(destination, record)
        return
    for key in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_HUB_DISABLE_TELEMETRY"):
        os.environ[key] = "1"
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    dll_handles = []
    runner = None
    stage = "runtime_setup"
    try:
        # Native DLL search is process-local; a missing directory is a setup error.
        for path in spec.get("dll_directories", []):
            dll_handles.append(os.add_dll_directory(path))
        stage = "model_load"
        module = importlib.import_module("seated_benchmark_" + spec["adapter"])
        before = time.perf_counter()
        runner = module.load(spec, args.repo_root)
        record["load_ms"] = (time.perf_counter() - before) * 1000
        stage = "setup_metadata"
        metadata = getattr(runner, "metadata", {})
        json.dumps(metadata, allow_nan=False)
        record["metadata"] = metadata
        record["state"] = "warming_up"
        record["environment"]["packages"] = {}
        for package in (
            "mediapipe",
            "torch",
            "torchvision",
            "transformers",
            "numpy",
            "pillow",
            "open-clip-torch",
            "timm",
            "laya",
            "mobileclip",
            "peft",
            "accelerate",
            "safetensors",
            "einops",
            "ftfy",
        ):
            try:
                record["environment"]["packages"][package] = importlib.metadata.version(package)
            except importlib.metadata.PackageNotFoundError:
                pass
        stage = "record_write"
        save(destination, record)
        before = time.perf_counter()
        try:
            warmup = runner.infer(args.inputs / images[0]["file"])
            warmup_elapsed = (time.perf_counter() - before) * 1000
            json.dumps(warmup, allow_nan=False)
            record["warmup"] = {
                "status": warmup["status"],
                "duration_ms": warmup_elapsed,
            }
            if warmup["status"] == "unsupported":
                record["warmup"]["duration_ms"] = None
        except Exception as exc:
            record["warmup"] = {"status": "error", "error": f"{type(exc).__name__}: {exc}"}
        record["state"] = "running"
        save(destination, record)
        for image in images:
            before = time.perf_counter()
            trial_stage = "inference"
            try:
                result = runner.infer(args.inputs / image["file"])
                elapsed = (time.perf_counter() - before) * 1000
                result.update(
                    model_id=spec["id"],
                    image_id=image["id"],
                    duration_ms=elapsed if result["status"] != "unsupported" else None,
                )
                # Validate before appending: a bad row must not poison the entire
                # atomic snapshot or erase earlier successfully recorded trials.
                trial_stage = "result_validation"
                json.dumps(result, allow_nan=False)
            except Exception as exc:
                result = failure(
                    spec, image, "error", f"{type(exc).__name__}: {exc}", stage=trial_stage
                )
                traceback.print_exc()
            record["results"].append(result)
            stage = "record_write"
            save(destination, record)
        record["state"] = "complete"
    except MemoryError as exc:
        record["state"] = "resource_limited"
        record["error"] = str(exc)
        record["failure_stage"] = stage
        record["environment"]["memory_at_limit"] = memory()
        fill_missing(record, spec, images, "not_run", str(exc), stage=stage)
    except Exception as exc:
        is_setup = stage in {"runtime_setup", "model_load"}
        record["state"] = "load_error" if is_setup else "worker_error"
        record["error"] = f"{type(exc).__name__}: {exc}"
        record["failure_stage"] = stage
        fill_missing(
            record,
            spec,
            images,
            "error" if is_setup else "not_run",
            record["error"],
            stage=stage,
        )
        traceback.print_exc()
    finally:
        close_errors = []
        for resource in [runner, *reversed(dll_handles)]:
            if resource is not None and hasattr(resource, "close"):
                try:
                    resource.close()
                except Exception as exc:
                    close_errors.append(f"{type(exc).__name__}: {exc}")
        if close_errors:
            record["cleanup_errors"] = close_errors
            if record.get("state") == "complete":
                record.update(
                    state="worker_error", error="Resource cleanup failed.", failure_stage="cleanup"
                )
        record["finished_at"] = now()
        save(destination, record)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, required=True)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--only", nargs="*")
    parser.add_argument("--worker")
    parser.add_argument("--timeout", type=int, default=7200)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    catalog = json.loads(args.catalog.read_text(encoding="utf-8-sig"))
    images = json.loads((args.inputs / "selection.json").read_text(encoding="utf-8-sig"))["images"]
    for image in images:
        image.setdefault("id", Path(image["file"]).stem)
        actual = hashlib.sha256((args.inputs / image["file"]).read_bytes()).hexdigest()
        if actual != image["sha256"]:
            raise ValueError(f"Input hash mismatch: {image['id']}")
    if args.worker:
        worker(args, next(m for m in catalog["models"] if m["id"] == args.worker), images)
        return
    progress = {"started_at": now(), "completed": [], "current": None}
    for spec in catalog["models"]:
        if args.only and spec["id"] not in args.only:
            continue
        progress["current"] = spec["id"]
        save(args.output / "progress.json", progress)
        runtime = catalog["runtimes"][spec["runtime_profile"]]
        env = os.environ.copy()
        env["PYTHONPATH"] = ";".join(runtime["package_paths"])
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        command = [
            runtime["python"],
            str(Path(__file__).resolve()),
            "--catalog",
            str(args.catalog.resolve()),
            "--inputs",
            str(args.inputs.resolve()),
            "--repo-root",
            str(args.repo_root.resolve()),
            "--output",
            str(args.output.resolve()),
            "--worker",
            spec["id"],
        ]
        print(f"{now()} START {spec['id']}", flush=True)
        destination = args.output / (spec["id"] + ".json")
        # Establish this attempt before launch; an early crash must not inherit
        # successful observations from a previous run in the same output folder.
        save(destination, {"model": spec, "started_at": now(), "state": "starting", "results": []})
        with (args.output / (spec["id"] + ".log")).open("w", encoding="utf-8") as log:
            try:
                completed = subprocess.run(
                    command,
                    env=env,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    timeout=args.timeout,
                    check=False,
                )
                outcome = {"model_id": spec["id"], "exit_code": completed.returncode}
            except subprocess.TimeoutExpired:
                outcome = {"model_id": spec["id"], "timeout_seconds": args.timeout}
            except OSError as exc:
                outcome = {"model_id": spec["id"], "launch_error": f"{type(exc).__name__}: {exc}"}
        finalize_process_record(destination, spec, images, outcome)
        progress["completed"].append(outcome)
        print(f"{now()} END {spec['id']} {outcome}", flush=True)
        save(args.output / "progress.json", progress)
    progress.update(current=None, finished_at=now())
    save(args.output / "progress.json", progress)


if __name__ == "__main__":
    main()
