"""Run pose perception. One JSON line per frame goes to stdout; status goes to stderr.

Each line follows the `pose` message of the tech stack: `frame_id`, `captured_ms`,
`inference_ms`, `runtime`, `model`, `keypoints` (17 x [x, y, confidence], normalized, or
null when no person is found), `image_size`, `person_confidence`, the chosen `box`, the
number of `candidates`, and the subject `lock` state.
"""

import argparse
import json
import sys
from pathlib import Path
from time import monotonic_ns

from .base import BACKEND_NAMES
from .subject import parse_roi


def _positive(value):
    number = int(value)
    if number <= 0:
        raise argparse.ArgumentTypeError("must be greater than zero")
    return number


def frame_record(frame_id: int, captured_ms: int, keypoints, runtime: str, model: str) -> dict:
    record = {
        "type": "pose",
        "frame_id": frame_id,
        "captured_ms": captured_ms,
        "runtime": runtime,
        "model": model,
        "keypoints": None,
        "person_confidence": 0.0,
    }
    if keypoints is not None:
        record.update(keypoints.to_dict())
    return record


def iter_video_frames(path: Path, every: int, max_frames: int | None):
    """Yield `(frame_index, captured_ms, rgb)` for every `every`-th frame of a video."""
    import cv2

    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        raise ValueError(f"Cannot open video {path}")
    fps = capture.get(cv2.CAP_PROP_FPS) or 30.0
    index = emitted = 0
    try:
        while max_frames is None or emitted < max_frames:
            ok, bgr = capture.read()
            if not ok:
                break
            if index % every == 0:
                yield index, round(index * 1000 / fps), cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                emitted += 1
            index += 1
    finally:
        capture.release()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("image", "camera", "video"):
        command = commands.add_parser(name)
        command.add_argument("--backend", choices=BACKEND_NAMES, default="executorch-xnnpack")
        command.add_argument("--model", type=Path, help="Path to the .pte or task bundle")
        command.add_argument("--confidence", type=float, default=0.25)
        command.add_argument("--roi", help="Region of interest x0,y0,x1,y1 in [0, 1]")
        command.add_argument("--lost-frames", type=int, default=10)
        if name in ("image", "video"):
            command.add_argument("path", type=Path)
        if name == "camera":
            command.add_argument("--camera-index", type=int, default=0)
            command.add_argument("--max-frames", type=_positive, default=100)
        if name == "video":
            command.add_argument("--every", type=_positive, default=1, help="Use every Nth frame")
            command.add_argument("--max-frames", type=_positive, default=None)
    args = parser.parse_args(argv)
    try:
        if args.command in ("image", "video") and not args.path.is_file():
            raise ValueError(f"{args.command.capitalize()} file does not exist")
        options = {"roi": parse_roi(args.roi), "lost_frames": args.lost_frames}
        if args.model is not None:
            model_option = {
                "executorch-xnnpack": "model_path",
                "executorch-qnn-rtmpose": "pte_path",
            }.get(args.backend, "bundle_path")
            options[model_option] = args.model
        if args.backend == "executorch-xnnpack":
            options["confidence_threshold"] = args.confidence
        from .base import load_backend

        backend = load_backend(args.backend, **options)
        try:
            if args.command == "image":
                import cv2

                bgr = cv2.imread(str(args.path))
                if bgr is None:
                    raise ValueError("Cannot decode image file")
                result = backend.infer(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
                record = frame_record(0, 0, result, backend.runtime, backend.model)
                print(json.dumps(record, allow_nan=False))
            elif args.command == "video":
                for index, captured_ms, rgb in iter_video_frames(
                    args.path, args.every, args.max_frames
                ):
                    result = backend.infer(rgb)
                    record = frame_record(
                        index, captured_ms, result, backend.runtime, backend.model
                    )
                    print(json.dumps(record, allow_nan=False), flush=True)
            else:
                from secondhands.capture.camera import Camera

                start = monotonic_ns()
                with Camera(args.camera_index) as camera:
                    for index in range(args.max_frames):
                        rgb = camera.read()
                        captured_ms = (monotonic_ns() - start) // 1_000_000
                        result = backend.infer(rgb)
                        record = frame_record(
                            index, captured_ms, result, backend.runtime, backend.model
                        )
                        print(json.dumps(record, allow_nan=False), flush=True)
        finally:
            backend.close()
        return 0
    except KeyboardInterrupt:
        return 130
    except ImportError as error:
        parser.error(str(error))
    except (OSError, RuntimeError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    sys.exit(main())
