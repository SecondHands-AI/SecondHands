"""Build the phase-classifier dataset from rule-engine labels on the team recordings.

Steps: run pose perception on each `.mov` under `videos/` (or reuse the JSONL under
`artifacts/keypoints/`), replay the frames through `SessionAnalyzer` to get the rule
phase per frame, turn the frames into normalised feature windows, augment the recordings,
add synthetic sit-to-stand traces built like the ones in `tests/test_analysis.py`, and
write `artifacts/phase-dataset/{X.npy, y.npy, meta.json}`. `meta.json` names the index
range of each split so `train.py` can hold out one recording at a time.

Labels come from the rules only, read from their events with
`phase_classifier.rule_labels` (seat-off, stand, stand-leave, and seated times rather than
the lagging live state). Each recording is labelled in two passes: the first learns the
seated-to-standing leg-drop range, the second replays with that range fixed so the first
rise is labelled like the others. A frame without confident hips and knees is `invalid`
whatever the rules hold. Windows use the running normaliser exactly as the live adapter does, so
the first rise of a session is seen with the floored, still-uncalibrated range.

Run from the repository root with `just phase-dataset` (the `uv run` command is in the
justfile).
"""

import argparse
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

import numpy as np

from secondhands.analysis.__main__ import iter_jsonl
from secondhands.analysis.phase_classifier import rule_labels
from secondhands.analysis.phase_features import (
    CLASSES,
    DEFAULT_STRIDE,
    PhaseWindowBuilder,
    describe,
)
from secondhands.analysis.session import SessionAnalyzer
from secondhands.perception.base import COCO_JOINTS, Keypoints

FPS = 60.0
IMAGE = (1280, 720)
CLASS_INDEX = {name: index for index, name in enumerate(CLASSES)}
Frames = list[Keypoints | None]


def ensure_keypoints(video: Path, jsonl: Path) -> None:
    """Write the perception JSONL for a video unless it already exists."""
    if jsonl.is_file() and jsonl.stat().st_size > 0:
        return
    jsonl.parent.mkdir(parents=True, exist_ok=True)
    print(f"perception: {video.name} -> {jsonl}", file=sys.stderr, flush=True)
    with jsonl.open("w") as handle:
        subprocess.run(
            [sys.executable, "-m", "secondhands.perception", "video", str(video)],
            stdout=handle,
            check=True,
        )


def load_frames(jsonl: Path) -> Frames:
    return [keypoints for _, keypoints in iter_jsonl(jsonl)]


def load_trace(jsonl: Path) -> tuple[Frames, float]:
    """A live tracker trace (`record_trace`): frames after any hands-free countdown, and
    the frame rate measured from `captured_ms` (live rates are far below a recording's)."""
    times: list[float] = []
    frames: Frames = []
    for line in jsonl.read_text().splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        if record.get("arming"):
            continue  # waiting for the raised hand or counting down: not part of the test
        times.append(float(record.get("captured_ms", 0.0)))
        frames.append(Keypoints.from_dict(record) if record.get("keypoints") else None)
    gaps = np.diff(np.asarray(times)) if len(times) > 1 else np.asarray([])
    gaps = gaps[gaps > 0]
    fps = 1000.0 / float(np.median(gaps)) if gaps.size else FPS
    return frames, fps


def phase_labels(frames: Frames, fps: float, protocol: str = "5xsts") -> list[str]:
    """The rules' phase per frame from their events, with the range fixed from a first pass."""
    first = SessionAnalyzer(protocol, "s-label", smoothing_ms=120.0)
    for index, keypoints in enumerate(frames):
        first.push(keypoints, index * 1000 / fps)
    analyzer = SessionAnalyzer(protocol, "s-label", smoothing_ms=120.0)
    span = first.summary().get("leg_drop_range")
    if span and span[1] - span[0] >= analyzer.protocol.min_range:
        analyzer.set_references(span[0], span[1])
    for index, keypoints in enumerate(frames):
        analyzer.push(keypoints, index * 1000 / fps)
    times = [index * 1000 / fps for index in range(len(frames))]
    return rule_labels(times, [True] * len(frames), analyzer.events)


def windows(frames: Frames, labels: list[str], fps: float, stride: int) -> tuple[list, list]:
    """Feature windows and class indices for one sequence, one window per frame."""
    builder = PhaseWindowBuilder(stride=stride)
    xs, ys = [], []
    for index, (keypoints, label) in enumerate(zip(frames, labels, strict=True)):
        vector = builder.push(keypoints, index * 1000 / fps)
        xs.append(vector)
        ys.append(CLASS_INDEX["invalid" if not builder.valid else label])
    return xs, ys


def sequence_windows(frames: Frames, fps: float, stride: int) -> tuple[list, list]:
    """Rule labels plus the windows the live adapter would build for them."""
    return windows(frames, phase_labels(frames, fps), fps, stride)


# --- augmentation on keypoint sequences -------------------------------------------------


def to_array(frames: Frames) -> tuple[np.ndarray, tuple[int, int]]:
    """`(n, 17, 3)` with NaN rows for frames without a person."""
    size = next((f.image_size for f in frames if f is not None), IMAGE)
    array = np.full((len(frames), len(COCO_JOINTS), 3), np.nan, dtype=np.float64)
    for index, keypoints in enumerate(frames):
        if keypoints is not None:
            array[index] = np.asarray(keypoints.joints)
    return array, size


def to_frames(array: np.ndarray, size: tuple[int, int]) -> Frames:
    frames: Frames = []
    for row in array:
        if np.isnan(row).any():
            frames.append(None)
            continue
        clipped = np.clip(row, 0.0, 1.0)
        joints = tuple((float(x), float(y), float(c)) for x, y, c in clipped)
        frames.append(Keypoints(joints, size, 0.0, "synthetic", "augmented", 0.9))
    return frames


def augment(frames: Frames, rng: np.random.Generator) -> Frames:
    """Time scale 0.8 to 1.2, framing change, coordinate jitter, and short gaps."""
    array, size = to_array(frames)
    scale = rng.uniform(0.8, 1.2)
    count = max(int(round(len(array) / scale)), 2)
    picks = np.round(np.linspace(0, len(array) - 1, count)).astype(int)
    array = array[picks].copy()
    # Camera framing: the whole skeleton scaled about the centre and shifted a little.
    zoom = rng.uniform(0.85, 1.15)
    shift = rng.uniform(-0.08, 0.08, size=2)
    array[:, :, :2] = (array[:, :, :2] - 0.5) * zoom + 0.5 + shift
    array[:, :, :2] += rng.normal(0.0, rng.uniform(0.001, 0.006), size=array[:, :, :2].shape)
    for _ in range(rng.integers(0, 4)):
        start = rng.integers(0, len(array))
        length = rng.integers(3, 31)
        if rng.random() < 0.5:
            array[start : start + length] = np.nan
        else:
            # Hips and knees lose confidence; the frame stays but is unusable.
            for name in ("left_hip", "right_hip", "left_knee", "right_knee"):
                array[start : start + length, COCO_JOINTS.index(name), 2] = 0.1
    return to_frames(array, size)


# --- synthetic traces, built like tests/test_analysis.py ------------------------------


def ramp(start: float, end: float, seconds: float, fps: float) -> list[float]:
    """An ease-in, ease-out transition, as a real rise or sit accelerates and brakes."""
    frames = max(int(round(seconds * fps)), 1)
    values = []
    for i in range(frames):
        u = (i + 1) / frames
        values.append(start + (end - start) * (u * u * (3 - 2 * u)))
    return values


def settle(peak: float, rest: float, seconds: float, fps: float) -> list[float]:
    """Overshoot past the resting value and ease back, like the trunk straightening."""
    return ramp(peak, rest, seconds, fps)


def sts_signal(rng: np.random.Generator, fps: float, seated: float, standing: float):
    """Leg-drop values per frame: rest seated, rise, hold standing, sit, rest; repeated."""
    span = standing - seated
    values = [seated] * int(rng.uniform(0.3, 2.0) * fps)
    for _ in range(int(rng.integers(1, 7))):
        if rng.random() < 0.15:
            # A shallow attempt the rules report but do not count.
            top = seated + rng.uniform(0.3, 0.65) * span
            values += ramp(seated, top, rng.uniform(0.2, 1.0), fps)
            values += [top] * int(rng.uniform(0.1, 0.5) * fps)
            values += ramp(top, seated, rng.uniform(0.2, 1.0), fps)
            values += [seated] * int(rng.uniform(0.3, 1.5) * fps)
        overshoot = standing + rng.uniform(0.0, 0.2) * span
        values += ramp(seated, overshoot, rng.uniform(0.15, 1.5), fps)
        values += settle(overshoot, standing, rng.uniform(0.1, 0.5), fps)
        values += [standing] * int(rng.uniform(0.1, 1.5) * fps)
        while rng.random() < 0.25:
            # A partial sit that turns back into a stand; the rules call all of it
            # sitting until the stand is confirmed again, as in the second recording.
            bottom = seated + rng.uniform(0.1, 0.45) * span
            values += ramp(standing, bottom, rng.uniform(0.2, 1.0), fps)
            values += [bottom] * int(rng.uniform(0.0, 0.3) * fps)
            values += ramp(
                bottom, standing + rng.uniform(0.0, 0.1) * span, rng.uniform(0.2, 1.0), fps
            )
            values += [standing] * int(rng.uniform(0.1, 1.0) * fps)
        undershoot = seated - rng.uniform(0.0, 0.1) * span
        values += ramp(standing, undershoot, rng.uniform(0.15, 1.5), fps)
        values += settle(undershoot, seated, rng.uniform(0.1, 0.5), fps)
        values += [seated] * int(rng.uniform(0.1, 2.0) * fps)
    return values


def synthetic_session(rng: np.random.Generator, fps: float) -> Frames:
    """A frontal person whose hips rise and whose knees stay put, as in the recordings."""
    seated = rng.uniform(0.15, 0.55)
    standing = rng.uniform(0.85, 1.35)
    torso_seated = rng.uniform(0.12, 0.3)
    hip_seated_y = rng.uniform(0.45, 0.7)
    travel = rng.uniform(0.06, 0.25)
    half_width = rng.uniform(0.03, 0.08)
    centre_x = rng.uniform(0.3, 0.7)
    confidence = rng.uniform(0.6, 0.99)
    size = (int(rng.choice([640, 1280, 1728])), int(rng.choice([480, 720, 1116])))
    # The projected torso lengthens towards standing and bumps while the trunk swings.
    torso_gain = rng.uniform(1.0, 1.5)
    bump = rng.uniform(0.0, 0.3)
    shin = rng.uniform(0.15, 0.3)
    signal = sts_signal(rng, fps, seated, standing)
    frames: Frames = []
    previous = signal[0]
    for drop in signal:
        fraction = (drop - seated) / (standing - seated)
        moving = min(abs(drop - previous) * fps / (standing - seated), 1.0)
        previous = drop
        torso = torso_seated * (1 + (torso_gain - 1) * fraction + bump * moving)
        hip_y = hip_seated_y - fraction * travel
        knee_y = hip_y + drop * torso
        ankle_y = knee_y + shin * torso + 0.15
        joints = {name: (centre_x, hip_y - torso - 0.1, confidence) for name in COCO_JOINTS}
        lean = rng.normal(0.0, 0.01)
        joints["left_shoulder"] = (centre_x - half_width + lean, hip_y - torso, confidence)
        joints["right_shoulder"] = (centre_x + half_width + lean, hip_y - torso, confidence)
        joints["left_hip"] = (centre_x - half_width * 0.8, hip_y, confidence)
        joints["right_hip"] = (centre_x + half_width * 0.8, hip_y, confidence)
        joints["left_knee"] = (centre_x - half_width, knee_y, confidence)
        joints["right_knee"] = (centre_x + half_width, knee_y, confidence)
        joints["left_ankle"] = (centre_x - half_width, min(ankle_y, 1.0), confidence)
        joints["right_ankle"] = (centre_x + half_width, min(ankle_y, 1.0), confidence)
        array = np.asarray([joints[name] for name in COCO_JOINTS], dtype=np.float64)
        array[:, :2] += rng.normal(0.0, 0.003, size=(len(COCO_JOINTS), 2))
        frames.append(to_frames(array[None], size)[0])
    return frames


# --- assembly -------------------------------------------------------------------------


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--videos", type=Path, default=Path("videos"))
    parser.add_argument("--keypoints", type=Path, default=Path("artifacts/keypoints"))
    parser.add_argument(
        "--traces",
        type=Path,
        default=None,
        help="Folder of live tracker traces (data/traces); each *.jsonl is one recording",
    )
    parser.add_argument("--out", type=Path, default=Path("artifacts/phase-dataset"))
    parser.add_argument("--stride", type=int, default=DEFAULT_STRIDE)
    parser.add_argument("--fps", type=float, default=FPS)
    parser.add_argument("--augmentations", type=int, default=8, help="Copies per recording")
    parser.add_argument("--synthetic", type=int, default=40, help="Synthetic sessions")
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args(argv)
    rng = np.random.default_rng(args.seed)

    videos = sorted(args.videos.glob("*.mov")) if args.videos.is_dir() else []
    traces = sorted(args.traces.glob("*.jsonl")) if args.traces else []
    if not videos and not traces:
        parser.error(f"No .mov recordings under {args.videos} and no traces given")
    recordings: dict[str, Frames] = {}
    rates: dict[str, float] = {}
    for trace in traces:
        name = f"trace-{trace.stem[:8]}"
        recordings[name], rates[name] = load_trace(trace)
        print(f"{name}: {len(recordings[name])} frames at {rates[name]:.1f} fps", file=sys.stderr)
    for index, video in enumerate(videos, start=1):
        name = f"recording-{index}"
        jsonl = args.keypoints / f"{name}.jsonl"
        ensure_keypoints(video, jsonl)
        recordings[name] = load_frames(jsonl)
        print(f"{name}: {len(recordings[name])} frames", file=sys.stderr, flush=True)

    xs: list[np.ndarray] = []
    ys: list[int] = []
    splits: dict[str, list[int]] = {}

    def add(name: str, x: list, y: list) -> None:
        splits[name] = [len(ys), len(ys) + len(y)]
        xs.extend(x)
        ys.extend(y)
        print(f"{name}: {len(y)} windows {dict(Counter(CLASSES[i] for i in y))}", file=sys.stderr)

    for name, frames in recordings.items():
        fps = rates.get(name, args.fps)
        add(name, *sequence_windows(frames, fps, args.stride))
        aug_x, aug_y = [], []
        for _ in range(args.augmentations):
            x, y = sequence_windows(augment(frames, rng), fps, args.stride)
            aug_x += x
            aug_y += y
        add(f"{name}-augmented", aug_x, aug_y)
    syn_x, syn_y = [], []
    for _ in range(args.synthetic):
        session = synthetic_session(rng, args.fps)
        if rng.random() < 0.5:
            session = [None] * int(rng.integers(0, 60)) + augment(session, rng)
        x, y = sequence_windows(session, args.fps, args.stride)
        syn_x += x
        syn_y += y
    add("synthetic", syn_x, syn_y)

    args.out.mkdir(parents=True, exist_ok=True)
    X = np.stack(xs).astype(np.float32)
    y = np.asarray(ys, dtype=np.int64)
    np.save(args.out / "X.npy", X)
    np.save(args.out / "y.npy", y)
    meta = describe(args.stride)
    meta.update(
        {
            "fps": args.fps,
            "recordings": {
                name: {"frames": len(frames), "keypoints": f"{name}.jsonl"}
                for name, frames in recordings.items()
            },
            "splits": splits,
            "class_counts": {
                split: {CLASSES[k]: int(v) for k, v in sorted(Counter(y[a:b]).items())}
                for split, (a, b) in splits.items()
            },
            "labels": (
                "rules: SessionAnalyzer 5xsts events (rise_start, stand, sit_start, seated "
                "times), leg-drop range fixed from a first pass"
            ),
            "augmentation": "time scale 0.8-1.2, framing zoom and shift, jitter, gaps",
            "seed": args.seed,
            "shape": list(X.shape),
        }
    )
    (args.out / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps({"windows": int(len(y)), "shape": list(X.shape), "out": str(args.out)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
