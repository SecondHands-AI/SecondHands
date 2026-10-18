"""Render observed seated-image benchmark JSON as an offline HTML report.

Usage: python experiments/render_seated_benchmark.py results.json report.html

Input has ``models``, ``images`` and ``results`` arrays. Every result references
``model_id`` and ``image_id``. A missing pair is displayed as ``not_run``, never
as a missed detection. Spatial coverage and semantic yes/no answers are reported
separately; this renderer does not calculate accuracy or infer ground truth.
Overlay coordinates must be in original-image pixels. Images remain separate,
relatively linked files.
"""

from __future__ import annotations

import argparse
import copy
import html
import json
import math
import re
from pathlib import Path
from urllib.parse import quote, urlsplit

PARTS = ("face", "hands", "knees", "legs")
STATUSES = {"ok", "error", "unsupported", "not_run"}
FEATURE_STATUSES = {"detected", "not_detected", "unsupported", "error", "not_run"}
CAPABILITIES = {"direct", "proxy", "semantic", "unsupported", "unknown"}


def finite_number(value: object, field: str, *, nonnegative: bool = False) -> None:
    """Reject values which cannot be represented honestly in charts/overlays."""
    if isinstance(value, bool) or not isinstance(value, (float, int)):
        raise ValueError(f"{field} must be a finite number")
    if not math.isfinite(value) or (nonnegative and value < 0):
        raise ValueError(f"{field} must be finite" + (" and nonnegative" if nonnegative else ""))


def normalize(data: dict) -> dict:
    """Validate identifiers and fill absent observations with explicit unknowns."""
    data = copy.deepcopy(data)
    data.setdefault("title", "Seated image model benchmark")
    data.setdefault("methodology", {})
    data.setdefault("environment", {})
    for collection in ("models", "images", "results"):
        if not isinstance(data.get(collection), list):
            raise ValueError(f"{collection} must be an array")
    ids = {}
    for collection in ("models", "images"):
        ids[collection] = set()
        for item in data[collection]:
            identifier = item.get("id")
            if not isinstance(identifier, str) or not identifier:
                raise ValueError(f"Every {collection} entry needs a nonempty string id")
            if identifier in ids[collection]:
                raise ValueError(f"Duplicate {collection} id: {identifier}")
            ids[collection].add(identifier)
    for model in data["models"]:
        model.setdefault("name", model["id"])
        model.setdefault("capabilities", {})
        for part in PARTS:
            capability = model["capabilities"].setdefault(part, "unknown")
            if capability not in CAPABILITIES:
                raise ValueError(f"Unknown {part} capability for {model['id']}: {capability}")
    for picture in data["images"]:
        filename = picture.get("filename", picture.get("file", f"{picture['id']}.jpg"))
        picture.setdefault("filename", filename)
        picture.setdefault("path", "../test%20images/" + quote(filename))
        path = urlsplit(picture["path"])
        if path.scheme or path.netloc or "\\" in picture["path"]:
            raise ValueError(f"Image {picture['id']} must have a relative local image path")
        for dimension in ("width", "height"):
            finite_number(picture.get(dimension), f"{picture['id']} {dimension}")
            if picture[dimension] <= 0:
                raise ValueError(f"{picture['id']} {dimension} must be positive")
    seen = set()
    for result in data["results"]:
        pair = (result.get("model_id"), result.get("image_id"))
        if pair[0] not in ids["models"] or pair[1] not in ids["images"]:
            raise ValueError(f"Result references an unknown model/image: {pair}")
        if pair in seen:
            raise ValueError(f"Duplicate result for {pair}")
        seen.add(pair)
        status = result.setdefault("status", "not_run")
        if status not in STATUSES:
            raise ValueError(f"Unknown result status: {status}")
        for field in ("duration_ms", "load_ms"):
            if result.get(field) is not None:
                finite_number(result[field], field, nonnegative=True)
        result.setdefault("features", {})
        for part, feature in result["features"].items():
            if part not in PARTS:
                raise ValueError(f"Unknown feature: {part}")
            if feature.get("status") not in FEATURE_STATUSES:
                raise ValueError(f"Unknown feature status for {pair}: {feature.get('status')}")
            if feature.get("count") is not None:
                finite_number(feature["count"], "feature count", nonnegative=True)
            if feature.get("confidence") is not None:
                finite_number(feature["confidence"], "feature confidence")
        overlay = result.get("overlay", {})
        for kind, fields in {
            "points": ("x", "y"),
            "lines": ("x1", "y1", "x2", "y2"),
            "boxes": ("x", "y", "width", "height"),
        }.items():
            for shape in overlay.get(kind, []):
                for field in fields:
                    finite_number(shape.get(field), f"overlay {kind} {field}")
                if kind == "boxes" and (shape["width"] < 0 or shape["height"] < 0):
                    raise ValueError("Overlay box dimensions cannot be negative")
    for model in data["models"]:
        for picture in data["images"]:
            if (model["id"], picture["id"]) not in seen:
                data["results"].append(
                    {
                        "model_id": model["id"],
                        "image_id": picture["id"],
                        "status": "not_run",
                        "notes": "No observation supplied for this model/image pair.",
                    }
                )
    return data


TEMPLATE_PATH = Path(__file__).with_name("seated_benchmark_template.html")


def render(data: dict) -> str:
    """Escape JSON independently of HTML so arbitrary notes cannot end a script."""
    data = normalize(data)
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    for character, escaped in (
        ("&", "\\u0026"),
        ("<", "\\u003c"),
        (">", "\\u003e"),
        ("\u2028", "\\u2028"),
        ("\u2029", "\\u2029"),
    ):
        payload = payload.replace(character, escaped)
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    replacements = {"__TITLE__": html.escape(str(data["title"])), "__DATA__": payload}
    return re.sub(r"__TITLE__|__DATA__", lambda match: replacements[match.group()], template)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Observed benchmark JSON")
    parser.add_argument("output", type=Path, help="Destination HTML file")
    args = parser.parse_args()
    data = json.loads(args.input.read_text(encoding="utf-8-sig"))
    output = render(data)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(output, encoding="utf-8")
    print(f"Rendered {len(data['models'])} models and {len(data['images'])} images: {args.output}")


if __name__ == "__main__":
    main()
