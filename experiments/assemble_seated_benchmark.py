"""Assemble observed worker records into public benchmark JSON and offline HTML.

The output paths are explicit: use a temporary directory while execution is in
progress. Missing records become not_run dispositions, never negative detections.
Private runtime configuration is excluded, and text redactions are marked.
"""

from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import os
import re
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path, PureWindowsPath
from urllib.parse import unquote

from render_seated_benchmark import PARTS, normalize, render

INTERRUPTED_STATES = {"worker_error", "process_error", "timeout"}
TERMINAL_STATES = {
    "complete",
    "load_error",
    "missing_checkpoint",
    "resource_limited",
    *INTERRUPTED_STATES,
}
RUNTIME_LABELS = {
    "mp": "MediaPipe CPU in x64 emulation on ARM64 Windows",
    "arm": "Native ARM64 CPU Python on Windows",
}
PRIVATE_KEYS = {
    "api_key",
    "access_token",
    "refresh_token",
    "password",
    "private_key",
    "username",
    "user",
    "user_name",
    "account",
    "account_name",
    "hostname",
    "host",
    "host_name",
    "ip",
    "ip_address",
    "home",
    "home_dir",
    "source_dir",
    "dll_directories",
    "package_paths",
    "python_path",
    "runtime_path",
    "snapshot",
    "snapshot_dir",
}
MODEL_FIELDS = {
    "id",
    "name",
    "adapter",
    "runtime_profile",
    "device",
    "dtype",
    "capabilities",
    "repo",
    "revision",
    "missing_reason",
    "notes",
}
CODE_FILES = (
    "experiments/benchmark_seated_models.py",
    "experiments/seated_benchmark_vision.py",
    "experiments/seated_benchmark_hf.py",
    "experiments/assemble_seated_benchmark.py",
    "experiments/render_seated_benchmark.py",
    "experiments/seated_benchmark_template.html",
)
WINDOWS_PATH = re.compile(r"(?i)\b[a-z]:[\\/][^\r\n\"'<>|;:]*")
UNC_PATH = re.compile(r"\\\\[^\s\\/]+[\\/][^\r\n\"'<>|;:]*")
UNC_HOST = re.compile(r"\\\\[a-z0-9._-]+(?=$|[\s,;])", re.IGNORECASE)
HOME_PATH = re.compile(r"/(?:Users|home|mnt/[a-z]/Users)/[^\r\n\"'<>|;:]*", re.IGNORECASE)
IP_ADDRESS = re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])")
IPV6_CANDIDATE = re.compile(r"(?<![\w:])(?:[a-f0-9]{0,4}:){2,}[a-f0-9:.%]+", re.IGNORECASE)
EMAIL_OR_ACCOUNT = re.compile(r"(?<![\w/])[^\s<>\"'@]+@[^\s<>\"'@]+")
ACCOUNT_IN_PATH = re.compile(r"(?i)(?:[a-z]:[\\/]Users[\\/]|/(?:Users|home)/)([^\\/]+)")


def parse_json(raw: bytes, name: str):
    def bad_constant(value):
        raise ValueError(f"Nonfinite JSON value in {name}: {value}")

    return json.loads(raw.decode("utf-8-sig"), parse_constant=bad_constant)


def read_json(path: Path):
    return parse_json(path.read_bytes(), path.name)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def strings(value):
    if isinstance(value, dict):
        for key, item in value.items():
            yield str(key)
            yield from strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)
    elif isinstance(value, str):
        yield value


class Sanitizer:
    """Strip private configuration and redact free-text paths without changing numbers."""

    def __init__(self, private_sources, extra_values=()):
        self.counts = Counter()
        names = set(extra_values)
        paths = set()
        for source in private_sources:
            for value in strings(source):
                for match in ACCOUNT_IN_PATH.finditer(value):
                    names.add(match.group(1))
                if re.match(r"(?i)^[a-z]:[\\/]", value) or value.startswith("\\\\"):
                    paths.add(value)
        for variable in ("USERNAME", "COMPUTERNAME"):
            if os.environ.get(variable):
                names.add(os.environ[variable])
        self.paths = sorted(paths, key=len, reverse=True)
        # These common folder labels do not identify a person and would damage prose.
        names -= {"Public", "Default", "All Users", "user", "User", "root"}
        self.names = sorted((name for name in names if len(name) >= 3), key=len, reverse=True)

    def _replace(self, pattern, marker, value, category):
        value, count = pattern.subn(marker, value)
        self.counts[category] += count
        return value

    def text(self, value):
        # Encoded paths can appear inside JSON-in-string or exception URLs.
        if "%" in value:
            decoded = unquote(value)
            if any(pattern.search(decoded) for pattern in (WINDOWS_PATH, UNC_PATH, HOME_PATH)):
                value = decoded
        for path in self.paths:
            value = self._replace(
                re.compile(re.escape(path), re.IGNORECASE),
                "[redacted local path]",
                value,
                "paths",
            )
        for pattern in (WINDOWS_PATH, UNC_PATH, UNC_HOST, HOME_PATH):
            value = self._replace(pattern, "[redacted local path]", value, "paths")
        value = self._replace(IP_ADDRESS, "[redacted IP address]", value, "addresses")

        def redact_ipv6(match):
            try:
                ipaddress.ip_address(match.group().split("%")[0])
            except ValueError:
                return match.group()
            self.counts["addresses"] += 1
            return "[redacted IP address]"

        value = IPV6_CANDIDATE.sub(redact_ipv6, value)
        value = self._replace(EMAIL_OR_ACCOUNT, "[redacted contact or account]", value, "accounts")
        for name in self.names:
            value = self._replace(
                re.compile(r"(?<!\w)" + re.escape(name) + r"(?!\w)", re.IGNORECASE),
                "[redacted account or host]",
                value,
                "accounts",
            )
        return value

    def clean(self, value):
        if isinstance(value, dict):
            result = {}
            for key, item in value.items():
                if key.lower() in PRIVATE_KEYS:
                    self.counts["private_fields_removed"] += 1
                    continue
                public_key = self.text(str(key))
                if public_key in result:
                    raise ValueError("Redaction would collapse distinct metadata keys")
                result[public_key] = self.clean(item)
            return result
        if isinstance(value, list):
            return [self.clean(item) for item in value]
        return self.text(value) if isinstance(value, str) else value


def output_kind(spec, record):
    kinds = {
        result["output_kind"] for result in record.get("results", []) if result.get("output_kind")
    }
    if len(kinds) == 1:
        return next(iter(kinds))
    if len(kinds) > 1:
        return "mixed"
    capabilities = set(spec["capabilities"].values())
    if "semantic" in capabilities:
        return "semantic_presence"
    if capabilities & {"direct", "proxy"}:
        return "spatial"
    if spec["id"] in {"mobilenet-v2", "mobilenet-v3-small", "hsemotion-efficientnet-b0"}:
        return "classification"
    if spec["id"] == "deeplabv3":
        return "segmentation"
    return "unsupported" if spec.get("missing_reason") else "unknown"


def per_image_workload(spec):
    """Describe the configured adapter protocol, not a count of executed calls."""
    model_id, repo = spec["id"], spec.get("repo", "")
    if spec.get("missing_reason"):
        return "No image inference protocol: no trained checkpoint."
    if model_id == "hsemotion-efficientnet-b0" or repo in {
        "convaiinnovations/laya",
        "convaiinnovations/laya-multilingual",
    }:
        return "Compatibility assessment only; no image inference."
    if spec.get("runtime_profile") == "mp":
        return "One MediaPipe task invocation per image; its internal pipeline may have stages."
    if spec.get("adapter") == "vision":
        return "One network forward per image, followed by task-specific decoding."
    if repo == "HuggingFaceTB/SmolVLM-500M-Instruct":
        return "Four independent generation requests per image, one yes/no question each."
    if repo == "OpenGVLab/InternVL3-1B":
        return "One generation request per image containing all four presence questions."
    if repo in {"LMDHQ-0420/vision-jev", "Jwuthrich/selfjev-4b-vision"}:
        return "Four independent backbone forwards per image, one decision question each."
    if repo == "apple/MobileCLIP2-S0":
        return "One image encoding compared with eight text embeddings cached during loading."
    if repo == "google/siglip2-base-patch16-224":
        return "One joint image/text call with eight descriptions, scored as four yes/no pairs."
    if repo in {
        "thaitea/laya-vision-201m",
        "Mapika/decider-2b-vision",
        "Cloudflare/clef-flash",
        "divyanshx11/JEVision",
    }:
        return "One library request containing four questions; internal forward work varies."
    return "Per-image protocol is not documented; inspect the runner configuration."


def memory_guard(record):
    """Recover validated preflight metadata without interpreting arbitrary error text."""
    plan = record.get("memory_guard") or record.get("metadata", {}).get("memory_preflight")
    if plan is None and record.get("state") == "resource_limited":
        error = record.get("error", "")
        marker = "Resource-limited before loading "
        if isinstance(error, str) and marker in error:
            start = error.find("{", error.index(marker) + len(marker))
            if start >= 0:
                try:
                    plan, _ = json.JSONDecoder().raw_decode(error[start:])
                except ValueError:
                    pass
    if not isinstance(plan, dict):
        return None
    try:
        json.dumps(plan, allow_nan=False)
    except (TypeError, ValueError):
        return None
    required = ("free_ram_bytes", "required_free_ram_bytes", "model_weight_bytes")
    byte_fields = set(required) | {key for key in plan if key.endswith("_bytes")}
    if any(type(plan.get(key)) is not int or plan[key] < 0 for key in byte_fields):
        return None
    if type(plan.get("fits_guard")) is not bool:
        return None
    if plan["fits_guard"] != (plan["free_ram_bytes"] >= plan["required_free_ram_bytes"]):
        return None
    if plan.get("dtype") not in {"float32", "bfloat16", "float16"}:
        return None
    return plan


def public_model(spec, record, sanitizer):
    model = {key: value for key, value in spec.items() if key in MODEL_FIELDS}
    profile = spec.get("runtime_profile", "unknown")
    model["runtime_label"] = RUNTIME_LABELS.get(profile, "Runtime profile unverified")
    implementation = record.get("metadata", {}).get("implementation", spec.get("adapter", ""))
    model["family"] = f"{implementation} | {model['runtime_label']}".lstrip(" |")
    model["output_kind"] = output_kind(spec, record)
    model["per_image_workload"] = per_image_workload(spec)
    model["worker_state"] = record.get("state", "record_missing")
    state = model["worker_state"]
    plan = memory_guard(record)
    guard_stop = (
        state == "resource_limited"
        and plan is not None
        and not plan["fits_guard"]
        and record.get("failure_stage") == "model_load"
    )
    model["setup_status"] = (
        "failed"
        if state == "load_error"
        else "unavailable"
        if state == "missing_checkpoint"
        or guard_stop
        or (
            state == "resource_limited"
            and record.get("failure_stage") in {"runtime_setup", "model_load"}
        )
        else "ready"
        if state == "complete"
        else "interrupted"
        if state in INTERRUPTED_STATES or state == "resource_limited"
        else "pending"
    )
    if record.get("error"):
        error_field = (
            "setup_error"
            if state == "load_error"
            else "resource_limit_reason"
            if state == "resource_limited"
            else "run_error"
        )
        model[error_field] = record["error"]
    metadata = record.get("metadata", {})
    model["metadata"] = metadata
    adapter_only = metadata.get("inference_performed") is False or (
        metadata.get("offline") is True
        and metadata.get("device") is None
        and set(metadata.get("capabilities", {}).values()) == {"unsupported"}
    )
    model["load_time_kind"] = "adapter_setup" if adapter_only else "model_load"
    model["environment"] = record.get("environment", {})
    for key in (
        "started_at",
        "finished_at",
        "load_ms",
        "warmup",
        "failure_stage",
        "process_outcome",
        "cleanup_errors",
    ):
        if key in record:
            model[key] = record[key]
    if plan is not None:
        model["memory_guard"] = plan
        model["memory_guard_status"] = "validated"
        model["planned_dtype"] = plan["dtype"]
        model["memory_guard_basis"] = (
            "Checkpoint-derived estimate against available physical RAM during this run; "
            "not measured peak RAM or an observed out-of-memory failure."
        )
    elif (
        "memory_guard" in record
        or "memory_preflight" in metadata
        or "Resource-limited before loading " in str(record.get("error", ""))
    ):
        model["memory_guard_status"] = "unparsed_or_invalid"
        model["memory_guard_diagnostic"] = (
            "Preflight data was present but could not be validated. No structured RAM "
            "estimate is claimed; inspect the retained resource reason or runner metadata."
        )
        if "memory_guard" in record:
            model["memory_guard_unvalidated"] = record["memory_guard"]
    # This is an observed setting only when the runner recorded it. MediaPipe
    # ignores the shared requested-thread value and manages its own threads.
    if profile == "mp":
        model["cpu_threads"] = "runtime-managed; not controlled by the benchmark"
    else:
        model["requested_cpu_threads"] = spec.get("cpu_threads")
        model["cpu_threads"] = metadata.get("cpu_threads", "not recorded")
    checkpoints = []
    for checkpoint in spec.get("checkpointfiles", []):
        if isinstance(checkpoint, str):
            checkpoints.append({"filename": PureWindowsPath(checkpoint).name})
        else:
            public = {
                key: value
                for key, value in checkpoint.items()
                if key
                in {"url", "sha256", "bytes", "verification", "git_blob_sha1", "source_blob_url"}
            }
            public["filename"] = PureWindowsPath(checkpoint.get("file") or checkpoint["path"]).name
            checkpoints.append(public)
    if metadata.get("checkpoint"):
        filename = PureWindowsPath(metadata["checkpoint"]).name
        if filename not in {item["filename"] for item in checkpoints}:
            checkpoints.append({"filename": filename})
    if checkpoints:
        model["checkpoint_records"] = checkpoints
        model["checkpoint_files"] = [item["filename"] for item in checkpoints]
    observation_notes = []
    for result in record.get("results", []):
        result_notes = result.get("notes") or []
        if isinstance(result_notes, str):
            result_notes = [result_notes]
        for note in result_notes:
            if note not in observation_notes:
                observation_notes.append(note)
    model["feature_mapping"] = {
        "catalog_capabilities": spec["capabilities"],
        "runner_configuration": metadata,
        "observation_notes": observation_notes,
    }
    notes = spec.get("notes") or []
    notes = [notes] if isinstance(notes, str) else list(notes)
    thread_label = "MediaPipe threads" if profile == "mp" else "PyTorch intra-op threads"
    notes.append(f"Runtime: {model['runtime_label']}. {thread_label}: {model['cpu_threads']}.")
    warmup = record.get("warmup")
    if warmup:
        if adapter_only:
            notes.append("Compatibility check only; no model loading or image warm-up occurred.")
        else:
            duration = warmup.get("duration_ms")
            timing = f"{duration:.3f} ms" if isinstance(duration, (int, float)) else "no timing"
            notes.append(f"Separate warm-up: {warmup.get('status', 'unknown')}, {timing}.")
    if spec.get("missing_reason"):
        notes.append(spec["missing_reason"])
    if guard_stop:
        notes.append(
            "Resource guard stopped setup for available physical RAM during this run; "
            "no image inference, measured peak RAM or model latency is claimed."
        )
    elif state == "resource_limited":
        notes.append(
            "The worker recorded a memory-related interruption. Its observed trials are "
            "retained; the record does not establish that a preflight guard stopped setup."
        )
    if state in INTERRUPTED_STATES:
        notes.append(
            f"Worker interrupted ({state}); completed observations are retained. "
            "Remaining pairs have explicit not-run dispositions."
        )
    model["notes"] = notes
    return sanitizer.clean(model)


def assemble(args):
    catalog = read_json(args.catalog)
    selection = read_json(args.selection)
    models = catalog["models"]
    images = selection["images"]
    if len(models) != args.expected_models or len(images) != args.expected_images:
        raise ValueError("Catalog and image counts do not match the requested benchmark scope")
    model_ids = [model["id"] for model in models]
    image_ids = [image.get("id", Path(image["file"]).stem) for image in images]
    if len(set(model_ids)) != len(model_ids) or len(set(image_ids)) != len(image_ids):
        raise ValueError("Catalog or selection contains duplicate identifiers")
    base = read_json(args.base) if args.base and args.base.exists() else {}
    base_images = {image["id"]: image for image in base.get("images", [])}
    public_images = []
    for image, image_id in zip(images, image_ids, strict=True):
        if sha256(args.image_root / image["file"]) != image["sha256"]:
            raise ValueError(f"Image hash does not match selection: {image_id}")
        merged = {**base_images.get(image_id, {}), **image, "id": image_id}
        merged.setdefault("filename", image["file"])
        merged.setdefault("path", "../test%20images/" + image["file"])
        merged.setdefault("attribution", image.get("required_attribution") or image.get("author"))
        public_images.append(merged)
    records = {}
    record_hashes = {}
    for path in sorted(args.records.glob("*.json")):
        if path.name == "progress.json":
            continue
        raw_record = path.read_bytes()
        record = parse_json(raw_record, path.name)
        if not isinstance(record, dict) or "model" not in record:
            raise ValueError(f"Unexpected non-worker JSON in record directory: {path.name}")
        model_id = record["model"]["id"]
        if model_id not in model_ids or model_id in records:
            raise ValueError(f"Unknown or duplicate worker model: {model_id}")
        records[model_id] = record
        record_hashes[model_id] = hashlib.sha256(raw_record).hexdigest()
    extra_values = read_json(args.private_values_file) if args.private_values_file else []
    if not isinstance(extra_values, list) or not all(isinstance(v, str) for v in extra_values):
        raise ValueError("Private-values file must contain an array of strings")
    sanitizer = Sanitizer([catalog, *records.values()], extra_values)
    native_checkpoints = []
    if args.native_checkpoints:
        for checkpoint in read_json(args.native_checkpoints):
            digest = checkpoint.get("sha256", "")
            if not re.fullmatch(r"[0-9a-f]{64}", digest):
                raise ValueError("Invalid native checkpoint SHA-256")
            native_checkpoints.append(
                {
                    "filename": PureWindowsPath(checkpoint["file"]).name,
                    "sha256": digest,
                }
            )
    public_models = []
    public_results = []
    terminal_models = []
    record_states = {}
    for spec in models:
        model_id = spec["id"]
        record = records.get(model_id, {})
        state = record.get("state", "record_missing")
        if record and record["model"] != spec:
            raise ValueError(f"Worker/catalog configuration mismatch: {model_id}")
        model = public_model(spec, record, sanitizer)
        model_checkpoints = [
            checkpoint
            for checkpoint in native_checkpoints
            if checkpoint["filename"] in model.get("checkpoint_files", [])
        ]
        if model_checkpoints:
            model["checkpoint_sha256"] = model_checkpoints
        public_models.append(model)
        by_image = {}
        for result in record.get("results", []):
            image_id = result.get("image_id")
            if result.get("model_id") != model_id or image_id not in image_ids:
                raise ValueError(f"Worker result references the wrong model or image: {model_id}")
            if image_id in by_image:
                raise ValueError(f"Duplicate worker trial: {model_id}/{image_id}")
            by_image[image_id] = result
        for image_id in image_ids:
            result = by_image.get(image_id)
            if result is None:
                reason = (
                    "Worker interrupted before this observation: " + str(record.get("error", state))
                    if state in INTERRUPTED_STATES
                    else "No worker observation has been received for this model/image pair."
                )
                result = {
                    "model_id": model_id,
                    "image_id": image_id,
                    "status": "not_run",
                    "duration_ms": None,
                    "features": {part: {"status": "not_run", "count": None} for part in PARTS},
                    "notes": reason,
                    "disposition_source": "assembler_missing_observation",
                }
            public_results.append(sanitizer.clean(result))
        record_states[model_id] = state
        terminal = state in TERMINAL_STATES
        if state == "missing_checkpoint" and not spec.get("missing_reason"):
            terminal = False
        if terminal and set(by_image) == set(image_ids):
            terminal_models.append(model_id)
    counts = Counter(result["status"] for result in public_results)
    complete = len(terminal_models) == len(models)
    limitations = any(counts[status] for status in ("error", "unsupported", "not_run"))
    limitations |= any(state in INTERRUPTED_STATES for state in record_states.values())
    limitations |= any(
        feature.get("status") == "error"
        for result in public_results
        for feature in result.get("features", {}).values()
    )
    run_status = (
        "completed_with_limitations"
        if complete and limitations
        else "completed"
        if complete
        else "in_progress"
    )
    report = {
        "schema_version": 1,
        "title": "Seated-image model comparison",
        "generated_at": datetime.now(UTC).isoformat(),
        "run_status": run_status,
        "expected_model_count": len(models),
        "environment": {
            "label": "Remote Windows laptop; CPU still-image runs",
            "device": args.device,
            "runtime_profiles": RUNTIME_LABELS,
            "runtime_notes": "Each model retains its observed environment and package versions.",
            "thread_policy": "MediaPipe manages threads; PyTorch intra-op setting is per model.",
        },
        "methodology": {
            "summary": (
                "Fixed ten-image comparison of the 22-entry remote catalog: 21 released models "
                "and one proposed untrained classifier. Two released entries are text-only. "
                "Each entry/image pair has an explicit disposition; a disposition does not "
                "necessarily represent image inference. Spatial outputs, text presence answers, "
                "classification and segmentation retain their distinct meanings."
            ),
            "timing_notes": (
                "Model loading and one separate warm-up on the first selected image precede "
                "one measured call per image. Loading includes loader-internal framework imports. "
                "Call elapsed time includes the adapter's image "
                "loading, preprocessing, inference and decoding. Warm-up and load times are "
                "excluded from the comparison median, and calls exclude JSON disk writes. "
                "The median includes only trials with valid overall status. A trial error may "
                "retain elapsed generation time in its record without entering that median. "
                "Error, unsupported and not-run records "
                "have no successful-inference latency. These are CPU calls on a shared device, "
                "not sustained frame rate, pure kernel latency or NPU measurements. Each row "
                "labels its configured per-image workload: one task invocation, multiple "
                "question requests, or joint scoring. These workloads and runtime profiles "
                "differ, so elapsed times are not comparisons of equal computational work."
            ),
            "limitations": [
                "No reference landmarks or clinical validation; coverage is not accuracy.",
                "Text yes/no answers have no coordinates or part counts; scores are uncalibrated.",
                "Class labels and person-segmentation pixels do not locate separate body parts.",
                "Seven full-length views, one with covered legs and two with cropped lower bodies.",
                "One call per image cannot establish robust latency or demographic fairness.",
                "Semantic image decoding caps the longest edge at 768 pixels before each "
                "model's preprocessing. InternVL uses one full-image 448x448 tile; "
                "MobileCLIP uses a shortest-edge resize and 256x256 center crop, which can "
                "exclude body parts near the image edges.",
                "Classifiers retain top-five labels and tensor summaries, not full logits. "
                "Segmentation retains class pixel counts and summaries, not full masks or logits.",
            ],
            "retained_outputs": {
                "spatial": "Returned coordinates, keypoints and scores.",
                "semantic_presence": "Returned answers or decision scores, with diagnostics.",
                "classification": "Top-five classes and tensor summaries; no full logits.",
                "segmentation": "Class pixel counts and tensor summaries; no full masks or logits.",
            },
        },
        "images": sanitizer.clean(public_images),
        "models": public_models,
        "results": public_results,
        "summary": {
            "planned_pairs": len(models) * len(images),
            "worker_records_received": len(records),
            "models_with_terminal_complete_records": len(terminal_models),
            "all_dispositions_collected": complete,
            "dispositions": {
                status: counts[status] for status in ("ok", "error", "unsupported", "not_run")
            },
            "worker_states": record_states,
            "missing_worker_models": [
                model_id for model_id in model_ids if model_id not in records
            ],
        },
        "provenance": {
            "catalog_document": {
                "source": "Remote checkout Wiki/references/models/device-downloads.md",
                "sha256": sha256(args.catalog_source),
            },
            "private_execution_catalog_sha256": sha256(args.catalog),
            "image_selection_sha256": sha256(args.selection),
            "image_sha256": {image["id"]: image["sha256"] for image in public_images},
            "private_worker_record_sha256": record_hashes,
            "native_checkpoint_sha256": sanitizer.clean(native_checkpoints),
            "source_records": [sanitizer.clean(read_json(path)) for path in args.source_records],
            "local_source_snapshot_sha256": {
                filename: sha256(args.source_root / filename)
                for filename in CODE_FILES
                if (args.source_root / filename).exists()
            },
            "source_snapshot_note": (
                "Source hashes describe local implementation files at assembly time. "
                "They do not independently attest which revision each remote process loaded. "
                "Runner metadata preserves additional upstream code hashes when recorded."
            ),
            "publication_redactions": dict(sanitizer.counts),
            "redaction_policy": (
                "Private configuration fields excluded; absolute local paths, known local "
                "account/host names, IP addresses and contact/account strings are marked redacted. "
                "Numeric model outputs, classifications and segmentation counts are preserved."
            ),
        },
    }
    return normalize(report)


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, required=True)
    parser.add_argument("--records", type=Path, required=True)
    parser.add_argument("--catalog-source", type=Path, required=True)
    parser.add_argument(
        "--selection", type=Path, default=root / "Wiki/model-benchmark/selection.json"
    )
    parser.add_argument("--image-root", type=Path, default=root / "Wiki/test images")
    parser.add_argument("--base", type=Path, default=root / "Wiki/model-benchmark/results.json")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--html", type=Path, required=True)
    parser.add_argument("--source-root", type=Path, default=root)
    parser.add_argument("--device", default="Snapdragon X Elite X1E80100")
    parser.add_argument("--private-values-file", type=Path)
    parser.add_argument("--native-checkpoints", type=Path)
    parser.add_argument("--source-records", type=Path, action="append", default=[])
    parser.add_argument("--expected-models", type=int, default=22)
    parser.add_argument("--expected-images", type=int, default=10)
    args = parser.parse_args()
    report = assemble(args)
    html = render(report)
    for path, content in (
        (args.output, json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)),
        (args.html, html),
    ):
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_text(content, encoding="utf-8")
        temporary.replace(path)
    print(json.dumps({"run_status": report["run_status"], "summary": report["summary"]}))


if __name__ == "__main__":
    main()
