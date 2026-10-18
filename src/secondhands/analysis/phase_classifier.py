"""Runtime adapter for the exported System 1 phase classifier, and its agreement with the rules.

`PhaseClassifier(pte_path)` loads an ExecuTorch `.pte` of `PhaseMLP` (see
`experiments/phase_classifier/`) through the ExecuTorch Python runtime. When the path is
`None`, the file is missing, or the runtime is not installed, `available` is `False` and
every call returns nothing, so a session runs unchanged without the model. The rules stay
authoritative: the classifier never changes counts or times, it only reports how often
its label matches the rules' phase.

The rules' phase per frame comes from their events, not from the counter's live state.
The state lags the movement by the debounce and by the time the smoothed velocity needs
to settle, while the `stand` and `rep_event` timestamps (`rise_start_ms`, `stand_ms`,
`sit_start_ms`, `seated_ms`) are the corrected boundaries the 5xSTS timing is built on.
`rule_phase_timeline(events)` turns a session's events into `(t_ms, phase)` boundaries
and `phase_at(t_ms, timeline)` reads the phase of one frame; a frame without usable hips
and knees counts as `invalid` whatever the rules hold across the gap.

`agreement_with_rules(frames, classifier)` replays `(t_ms, keypoints)` pairs through
`SessionAnalyzer` and `PhaseWindowBuilder` side by side and returns the fraction of
frames where the classifier's argmax equals the rules' phase, plus the same fraction per
completed repetition.
"""

from bisect import bisect_right
from collections.abc import Iterable
from pathlib import Path
from statistics import median
from time import perf_counter
from typing import Any

import numpy as np

from secondhands.perception.base import Keypoints

from .phase_features import CLASSES, DEFAULT_STRIDE, WINDOW_SIZE, PhaseWindowBuilder
from .session import SessionAnalyzer

DEFAULT_PTE_PATH = Path("artifacts/phase-classifier/phase_mlp_xnnpack.pte")
Timeline = list[tuple[float, str]]


def softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits - logits.max()
    weights = np.exp(shifted)
    return weights / weights.sum()


def rule_phase_timeline(events: Iterable[dict[str, Any]]) -> Timeline:
    """Phase boundaries from the rules' events, sorted by time.

    Every `phase` event starts a phase at its confirmed time. The rising phase before a
    `stand` is moved back to that stand's `rise_start_ms` (seat-off) and the sitting
    phase before a `rep_event` to its `sit_start_ms` (leaving the stand), because those
    are the boundaries the rules report as timing.
    """
    events = list(events)
    boundaries: list[list[Any]] = [
        [float(e["t_ms"]), e["phase"]] for e in events if e["type"] == "phase"
    ]

    def move(phase: str, before: float, to: float) -> None:
        for boundary in reversed(boundaries):
            if boundary[1] == phase and boundary[0] <= before:
                boundary[0] = min(boundary[0], float(to))
                return

    for event in events:
        if event["type"] == "stand":
            move("rising", event["t_ms"], event["rise_start_ms"])
        elif event["type"] == "rep_event":
            move("sitting", event["seated_ms"], event["sit_start_ms"])
    boundaries.sort(key=lambda b: b[0])
    return [(t, phase) for t, phase in boundaries]


def phase_at(t_ms: float, timeline: Timeline) -> str:
    """The rules' phase at `t_ms`; frames before the first boundary take its phase."""
    if not timeline:
        return "seated"
    index = bisect_right([t for t, _ in timeline], t_ms)
    return timeline[max(index - 1, 0)][1]


def rule_labels(times: Iterable[float], valid: Iterable[bool], events) -> list[str]:
    """One label per frame: the rules' phase, or `invalid` when the frame had no pose."""
    timeline = rule_phase_timeline(events)
    starts = [t for t, _ in timeline]
    labels = []
    for t_ms, ok in zip(times, valid, strict=True):
        if not ok:
            labels.append("invalid")
            continue
        index = bisect_right(starts, t_ms)
        labels.append(timeline[max(index - 1, 0)][1] if timeline else "seated")
    return labels


class PhaseClassifier:
    """Predict the phase of one feature window with the ExecuTorch runtime."""

    def __init__(self, pte_path: Path | str | None, classes: tuple[str, ...] = CLASSES):
        self.classes = classes
        self.path = Path(pte_path) if pte_path is not None else None
        self.available = False
        self.reason = "no model path"
        self.forward_ms: list[float] = []
        self._method = None
        self._torch = None
        if self.path is None:
            return
        if not self.path.is_file():
            self.reason = f"missing {self.path}"
            return
        try:
            import torch
            from executorch.runtime import Runtime
        except ImportError:
            self.reason = "executorch runtime not installed"
            return
        self._torch = torch
        self._program = Runtime.get().load_program(str(self.path))
        self._method = self._program.load_method("forward")
        self.available = True
        self.reason = "loaded"

    def logits(self, window: np.ndarray) -> np.ndarray | None:
        if not self.available or self._method is None or self._torch is None:
            return None
        vector = np.asarray(window, dtype=np.float32).reshape(1, -1)
        if vector.shape[1] != WINDOW_SIZE:
            raise ValueError(f"Expected a window of {WINDOW_SIZE} floats, got {vector.shape[1]}")
        tensor = self._torch.from_numpy(np.ascontiguousarray(vector))
        start = perf_counter()
        output = self._method.execute([tensor])[0]
        self.forward_ms.append((perf_counter() - start) * 1000)
        return output.numpy().reshape(-1)

    def predict(self, window: np.ndarray) -> tuple[str, list[float]] | None:
        """`(label, probabilities)` for one flattened window, or `None` when unavailable."""
        logits = self.logits(window)
        if logits is None:
            return None
        probabilities = softmax(logits)
        return self.classes[int(probabilities.argmax())], [
            round(float(p), 4) for p in probabilities
        ]

    @property
    def median_ms(self) -> float | None:
        return round(median(self.forward_ms), 3) if self.forward_ms else None


class AgreementTracker:
    """Collect classifier labels during a session; compare with the rules' events at the end."""

    def __init__(self, classifier: PhaseClassifier, stride: int = DEFAULT_STRIDE):
        self.classifier = classifier
        self.builder = PhaseWindowBuilder(stride=stride)
        self.frames: list[tuple[float, bool, str]] = []

    def step(self, keypoints: Keypoints | None, t_ms: float) -> str | None:
        """Feed one frame; returns the classifier's label, or `None` without a model."""
        window = self.builder.push(keypoints, t_ms)
        prediction = self.classifier.predict(window)
        if prediction is None:
            return None
        self.frames.append((t_ms, self.builder.valid, prediction[0]))
        return prediction[0]

    def summary(self, events: list[dict[str, Any]], reps: list[dict[str, Any]]) -> dict[str, Any]:
        truth = rule_labels(
            (t for t, _, _ in self.frames), (ok for _, ok, _ in self.frames), events
        )
        by_phase = {name: [0, 0] for name in CLASSES}
        confusion: dict[str, dict[str, int]] = {}
        agreed = 0
        for (_, _, label), expected in zip(self.frames, truth, strict=True):
            by_phase[expected][1] += 1
            confusion.setdefault(expected, {}).setdefault(label, 0)
            confusion[expected][label] += 1
            if label == expected:
                agreed += 1
                by_phase[expected][0] += 1
        per_rep = []
        for rep in reps:
            inside = [
                label == expected
                for (t_ms, _, label), expected in zip(self.frames, truth, strict=True)
                if rep["rise_start_ms"] <= t_ms <= rep["seated_ms"]
            ]
            per_rep.append(
                {
                    "rep": rep["rep"],
                    "frames": len(inside),
                    "agreement": round(sum(inside) / len(inside), 3) if inside else None,
                }
            )
        return {
            "frames": len(self.frames),
            "agreement": round(agreed / len(self.frames), 3) if self.frames else None,
            "by_phase": {
                name: (round(hit / total, 3) if total else None)
                for name, (hit, total) in by_phase.items()
            },
            "confusion": confusion,
            "per_rep": per_rep,
            "median_ms": self.classifier.median_ms,
        }


def agreement_with_rules(
    frames: Iterable[tuple[float, Keypoints | None]],
    classifier: PhaseClassifier,
    protocol: str = "5xsts",
    stride: int = DEFAULT_STRIDE,
    smoothing_ms: float = 120.0,
) -> dict[str, Any] | None:
    """Replay `(t_ms, keypoints)` pairs; `None` when the classifier is unavailable."""
    if not classifier.available:
        return None
    analyzer = SessionAnalyzer(protocol, "s-agreement", smoothing_ms=smoothing_ms)
    tracker = AgreementTracker(classifier, stride)
    for t_ms, keypoints in frames:
        analyzer.push(keypoints, t_ms)
        tracker.step(keypoints, t_ms)
    result = tracker.summary(analyzer.events, analyzer.reps)
    result["reps"] = analyzer.summary()["reps"]
    return result
