"""Perception command line: download the pose bundle or print keypoints for one image."""

import argparse
import json
import sys
from pathlib import Path


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m secondhands.perception")
    commands = parser.add_subparsers(dest="command", required=True)
    download = commands.add_parser(
        "download-pose-model", help="Download the MediaPipe Pose Landmarker bundle"
    )
    download.add_argument("--model-dir", type=Path, default=Path("artifacts/mediapipe"))
    image = commands.add_parser("image", help="Print COCO-17 keypoints for a local image")
    image.add_argument("path", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "download-pose-model":
            from .assets import download_pose_model

            print(download_pose_model(args.model_dir))
        else:
            if not args.path.is_file():
                raise FileNotFoundError(f"No image at {args.path}")
            import cv2

            from .mediapipe_pose import MediaPipePose

            bgr = cv2.imread(str(args.path))
            if bgr is None:
                raise ValueError("Unreadable image")
            pose = MediaPipePose()
            try:
                keypoints, inference_ms = pose.infer(
                    cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB), timestamp_ms=0
                )
            finally:
                pose.close()
            print(json.dumps({"keypoints": keypoints, "inference_ms": inference_ms}))
    except (OSError, ValueError, RuntimeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
