"""Replay recorded keypoints or a video through the analysis engine.

`python -m secondhands.analysis replay <file.jsonl | video> [--protocol cs-30|5xsts|squat|
step-2min|balance-sbs|balance-knee-lift|balance-side-leg]` prints one JSON line per
event, then the `session_summary` as the last line. A JSONL
input is what `python -m secondhands.perception video ...` writes; a video is run
through the pose backend first, which needs the `pose` extra and the exported model.
`--every N` keeps every Nth frame of either input, which emulates a lower frame rate
from a 60 frames-per-second recording (`--every 6` is about 10 frames per second).
`--classifier <phase .pte>` also runs the System 1 phase classifier beside the rules and
adds `classifier_agreement` and `classifier_median_ms` to the summary; the rules stay
authoritative and the counts do not change. The walking protocols (`gait-4m`, `tug`)
take the course lines as `--course axis,start,finish,metres` and the TUG start cue as
`--cue-ms` (the recording time of the spoken "Go").
"""

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path

from secondhands.perception.base import Keypoints

from .gait import Course
from .phase_classifier import AgreementTracker, PhaseClassifier
from .phase_features import DEFAULT_STRIDE
from .session import PROTOCOLS, Protocol, SessionAnalyzer


def parse_course(text: str | None, protocol: Protocol) -> Protocol:
    """`axis,start,finish,metres` onto the protocol's course; `None` keeps the default."""
    if text is None:
        return protocol
    if protocol.course is None:
        raise ValueError("This protocol has no course")
    parts = text.split(",")
    if len(parts) != 4:
        raise ValueError("--course takes axis,start,finish,metres")
    options = {
        "axis": parts[0],
        "start": float(parts[1]),
        "finish": float(parts[2]),
        "metres": float(parts[3]),
    }
    return replace(protocol, course=Course.from_options(options, protocol.course))


def iter_jsonl(path: Path, every: int = 1):
    with path.open() as handle:
        index = 0
        for line in handle:
            line = line.strip()
            if not line:
                continue
            index += 1
            if (index - 1) % every:
                continue
            record = json.loads(line)
            keypoints = Keypoints.from_dict(record) if record.get("keypoints") else None
            yield record.get("captured_ms", record.get("timestamp_ms", 0)), keypoints


def iter_video(path: Path, every: int, backend_name: str, model: Path | None):
    from secondhands.perception.__main__ import iter_video_frames
    from secondhands.perception.base import load_backend

    options = {}
    if model is not None:
        options["model_path" if backend_name == "executorch-xnnpack" else "bundle_path"] = model
    backend = load_backend(backend_name, **options)
    try:
        for _, captured_ms, rgb in iter_video_frames(path, every, None):
            yield captured_ms, backend.infer(rgb)
    finally:
        backend.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    replay = commands.add_parser("replay")
    replay.add_argument("path", type=Path)
    replay.add_argument("--protocol", choices=sorted(PROTOCOLS), default="cs-30")
    replay.add_argument("--session-id", default="s-replay")
    replay.add_argument("--smoothing-ms", type=float, default=SessionAnalyzer.DEFAULT_SMOOTHING_MS)
    replay.add_argument("--every", type=int, default=1, help="Use every Nth frame of the input")
    replay.add_argument("--backend", default="executorch-xnnpack")
    replay.add_argument("--model", type=Path)
    replay.add_argument("--summary-only", action="store_true")
    replay.add_argument("--classifier", type=Path, help="Phase classifier .pte to compare")
    replay.add_argument("--classifier-stride", type=int, default=DEFAULT_STRIDE)
    replay.add_argument("--course", help="Walking protocols: axis,start,finish,metres")
    replay.add_argument("--cue-ms", type=float, help="TUG: time of the spoken start cue")
    args = parser.parse_args(argv)
    try:
        if not args.path.is_file():
            raise ValueError("Input file does not exist")
        if args.every <= 0:
            raise ValueError("--every must be greater than zero")
        protocol = parse_course(args.course, PROTOCOLS[args.protocol])
        analyzer = SessionAnalyzer(protocol, args.session_id, smoothing_ms=args.smoothing_ms)
        cued = args.cue_ms is None
        tracker = None
        if args.classifier is not None:
            classifier = PhaseClassifier(args.classifier)
            if not classifier.available:
                raise ValueError(f"Cannot load the phase classifier: {classifier.reason}")
            tracker = AgreementTracker(classifier, args.classifier_stride)
        frames = (
            iter_jsonl(args.path, args.every)
            if args.path.suffix.lower() in (".jsonl", ".json", ".ndjson")
            else iter_video(args.path, args.every, args.backend, args.model)
        )
        for t_ms, keypoints in frames:
            if not cued and t_ms >= args.cue_ms:
                cued = True
                event = analyzer.cue(t_ms)
                if not args.summary_only:
                    print(json.dumps(event, allow_nan=False), flush=True)
            for event in analyzer.push(keypoints, t_ms):
                if not args.summary_only:
                    print(json.dumps(event, allow_nan=False), flush=True)
            if tracker is not None:
                tracker.step(keypoints, t_ms)
        summary = analyzer.summary()
        if tracker is not None:
            agreement = tracker.summary(analyzer.events, analyzer.reps)
            summary["classifier_median_ms"] = agreement.pop("median_ms")
            summary["classifier_agreement"] = agreement
            summary["classifier_model"] = str(args.classifier)
        print(json.dumps(summary, allow_nan=False))
        return 0
    except KeyboardInterrupt:
        return 130
    except ImportError as error:
        parser.error(str(error))
    except (OSError, RuntimeError, ValueError, KeyError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    sys.exit(main())
