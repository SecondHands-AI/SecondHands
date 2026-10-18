"""Replay recorded keypoints or a video through the analysis engine.

`python -m secondhands.analysis replay <file.jsonl | video> [--protocol cs-30|5xsts|squat]`
prints one JSON line per event, then the `session_summary` as the last line. A JSONL
input is what `python -m secondhands.perception video ...` writes; a video is run
through the pose backend first, which needs the `pose` extra and the exported model.
`--every N` keeps every Nth frame of either input, which emulates a lower frame rate
from a 60 frames-per-second recording (`--every 6` is about 10 frames per second).
"""

import argparse
import json
import sys
from pathlib import Path

from secondhands.perception.base import Keypoints

from .session import PROTOCOLS, SessionAnalyzer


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
    args = parser.parse_args(argv)
    try:
        if not args.path.is_file():
            raise ValueError("Input file does not exist")
        if args.every <= 0:
            raise ValueError("--every must be greater than zero")
        analyzer = SessionAnalyzer(args.protocol, args.session_id, smoothing_ms=args.smoothing_ms)
        frames = (
            iter_jsonl(args.path, args.every)
            if args.path.suffix.lower() in (".jsonl", ".json", ".ndjson")
            else iter_video(args.path, args.every, args.backend, args.model)
        )
        for t_ms, keypoints in frames:
            for event in analyzer.push(keypoints, t_ms):
                if not args.summary_only:
                    print(json.dumps(event, allow_nan=False), flush=True)
        print(json.dumps(analyzer.summary(), allow_nan=False))
        return 0
    except KeyboardInterrupt:
        return 130
    except ImportError as error:
        parser.error(str(error))
    except (OSError, RuntimeError, ValueError, KeyError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    sys.exit(main())
