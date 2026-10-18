# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = [
#   "executorch==1.5.1",
#   "torch==2.14.1",
#   "torchvision==0.29.1",
#   "onnx>=1.17,<2",
#   "onnxruntime>=1.20,<2",
#   "onnx2torch>=1.5,<2",
#   "onnxslim>=0.1.50,<1",
#   "numpy>=2,<3",
#   "opencv-python>=4.10,<5",
#   "requests>=2.32,<3",
# ]
#
# [[tool.uv.index]]
# name = "pytorch-cpu"
# url = "https://download.pytorch.org/whl/cpu"
# explicit = true
#
# [tool.uv.sources]
# torch = { index = "pytorch-cpu" }
# torchvision = { index = "pytorch-cpu" }
# ///
"""RTMPose (COCO 17 keypoints, SimCC head) as pure PyTorch, without mmpose or mmcv.

Usage: uv run --locked --script experiments/rtmpose_onnx_executorch.py [--variant s|t|m]

Route: official OpenMMLab mmdeploy SDK ONNX (Apache-2.0, as hosted for rtmlib)
-> onnxruntime reference on a person crop of the public Ultralytics bus.jpg
-> onnx2torch conversion (pure torch.nn.Module) -> torch.export -> .pt2
-> ExecuTorch XNNPACK .pte run through the ExecuTorch Python runtime.

Everything downloaded or produced lives under the ignored artifacts/rtmpose/.
The .pt2 is the input for experiments/qnn/export_rtmpose_qnn.py on the laptop.
Timings are CPU timings on the machine that runs the script.
"""

import argparse
import hashlib
import json
import os
import platform
import sys
import time
import zipfile
from importlib.metadata import version
from pathlib import Path

import cv2
import numpy as np
import onnx
import onnxruntime as ort
import requests
import torch
from onnx2torch import convert

ONNX_BASE = "https://download.openmmlab.com/mmpose/v1/projects/rtmposev1/onnx_sdk/"
VARIANTS = {
    "t": "rtmpose-t_simcc-body7_pt-body7_420e-256x192-026a1439_20230504",
    "s": "rtmpose-s_simcc-body7_pt-body7_420e-256x192-acd4a1ef_20230504",
    "m": "rtmpose-m_simcc-body7_pt-body7_420e-256x192-e48f03d0_20230504",
}
SAMPLE_IMAGE = "https://ultralytics.com/images/bus.jpg"
INPUT_W, INPUT_H = 192, 256
MEAN = np.array([123.675, 116.28, 103.53], dtype=np.float32)
STD = np.array([58.395, 57.12, 57.375], dtype=np.float32)
SIMCC_SPLIT_RATIO = 2.0
# Fixed crop of the central standing person in bus.jpg (x1, y1, x2, y2), by hand.
PERSON_BOX = (220.0, 408.0, 344.0, 860.0)
COCO_NAMES = [
    "nose", "left_eye", "right_eye", "left_ear", "right_ear", "left_shoulder",
    "right_shoulder", "left_elbow", "right_elbow", "left_wrist", "right_wrist",
    "left_hip", "right_hip", "left_knee", "right_knee", "left_ankle", "right_ankle",
]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url, dest):
    if not dest.exists():
        with requests.get(url, stream=True, timeout=120) as r:
            r.raise_for_status()
            with open(dest, "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
    return dest


def fetch_onnx(variant, work_dir):
    name = VARIANTS[variant]
    url = ONNX_BASE + name + ".zip"
    download_dir = work_dir / "download"
    download_dir.mkdir(parents=True, exist_ok=True)
    zip_path = download(url, download_dir / (name + ".zip"))
    with zipfile.ZipFile(zip_path) as zf:
        member = next(m for m in zf.namelist() if m.endswith("end2end.onnx"))
        onnx_path = download_dir / name / "end2end.onnx"
        if not onnx_path.exists():
            onnx_path.parent.mkdir(parents=True, exist_ok=True)
            onnx_path.write_bytes(zf.read(member))
    return url, zip_path, onnx_path


def strip_empty_optional_inputs(model):
    """Drop trailing "" inputs (omitted ONNX optionals, e.g. Clip max); onnx2torch rejects them."""
    patched = []
    for node in model.graph.node:
        inputs = list(node.input)
        while inputs and inputs[-1] == "":
            inputs.pop()
        if len(inputs) != len(node.input):
            patched.append(node.op_type)
            del node.input[:]
            node.input.extend(inputs)
    return patched


class StaticReshape(torch.nn.Module):
    """Reshape with a shape known at conversion time; 0 keeps the input dimension."""

    def __init__(self, shape):
        super().__init__()
        self.shape = [int(v) for v in shape]

    def forward(self, x):
        return x.reshape([x.shape[i] if v == 0 else v for i, v in enumerate(self.shape)])


def staticize_reshapes(module):
    """Replace onnx2torch OnnxReshape nodes fed by constant initializers with StaticReshape.

    onnx2torch's forward branches on the shape tensor's values (torch.any(shape == 0)),
    which torch.export rejects as data dependent even though the tensor is a constant.
    """
    from onnx2torch.node_converters.reshape import OnnxReshape

    replaced = 0
    for node in list(module.graph.nodes):
        if node.op != "call_module" or not isinstance(module.get_submodule(node.target), OnnxReshape):
            continue
        shape_node = node.args[1]
        if shape_node.op != "get_attr":
            continue
        shape = module
        for part in shape_node.target.split("."):
            shape = getattr(shape, part)
        module.set_submodule(node.target, StaticReshape(shape.tolist()))
        node.args = (node.args[0],)
        replaced += 1
    module.graph.eliminate_dead_code()
    module.recompile()
    return replaced


def crop_box(box, aspect=INPUT_W / INPUT_H, padding=1.25):
    """mmpose bbox_xyxy2cs: centre, padded scale, aspect fixed to the model input."""
    x1, y1, x2, y2 = box
    center = np.array([(x1 + x2) / 2, (y1 + y2) / 2], dtype=np.float32)
    w, h = (x2 - x1) * padding, (y2 - y1) * padding
    if w > h * aspect:
        h = w / aspect
    else:
        w = h * aspect
    return center, np.array([w, h], dtype=np.float32)


def preprocess(image_bgr, center, scale):
    """Warp the padded box to 192x256, BGR->RGB, normalise; return NCHW float tensor."""
    w, h = scale
    src = np.array(
        [center - [w / 2, h / 2], center + [w / 2, -h / 2], center + [-w / 2, h / 2]],
        dtype=np.float32,
    )
    dst = np.array([[0, 0], [INPUT_W, 0], [0, INPUT_H]], dtype=np.float32)
    warp = cv2.getAffineTransform(src, dst)
    crop = cv2.warpAffine(image_bgr, warp, (INPUT_W, INPUT_H), flags=cv2.INTER_LINEAR)
    rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB).astype(np.float32)
    normalised = (rgb - MEAN) / STD
    return crop, torch.from_numpy(normalised.transpose(2, 0, 1).copy())[None]


def decode_simcc(simcc_x, simcc_y, center, scale):
    """argmax per axis / split ratio -> crop pixels -> image pixels; score = min(max_x, max_y)."""
    x_loc = simcc_x[0].argmax(axis=1).astype(np.float32)
    y_loc = simcc_y[0].argmax(axis=1).astype(np.float32)
    scores = np.minimum(simcc_x[0].max(axis=1), simcc_y[0].max(axis=1))
    crop_xy = np.stack([x_loc, y_loc], axis=1) / SIMCC_SPLIT_RATIO
    image_xy = crop_xy / [INPUT_W, INPUT_H] * scale + center - scale / 2
    return crop_xy, image_xy, scores


def draw(image, points, scores, path):
    canvas = image.copy()
    for (x, y), s in zip(points, scores, strict=True):
        colour = (0, 255, 0) if s > 0.3 else (0, 0, 255)
        cv2.circle(canvas, (int(round(x)), int(round(y))), 4, colour, -1)
    cv2.imwrite(str(path), canvas)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variant", choices=sorted(VARIANTS), default="s")
    parser.add_argument("--repeats", type=int, default=10)
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    work_dir = Path(os.environ.get("RTMPOSE_OUT_DIR", repo_root / "artifacts" / "rtmpose"))
    work_dir.mkdir(parents=True, exist_ok=True)
    torch.manual_seed(0)

    url, zip_path, onnx_path = fetch_onnx(args.variant, work_dir)
    onnx_model = onnx.load(str(onnx_path))
    onnx.checker.check_model(onnx_model)
    print("ONNX", onnx_path, "opset", [o.version for o in onnx_model.opset_import], flush=True)

    image_path = download(SAMPLE_IMAGE, work_dir / "bus.jpg")
    image = cv2.imread(str(image_path))
    center, scale = crop_box(PERSON_BOX)
    crop, x = preprocess(image, center, scale)
    cv2.imwrite(str(work_dir / "bus_crop.jpg"), crop)

    # Step 3: onnxruntime reference.
    session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    input_name = session.get_inputs()[0].name
    output_names = [o.name for o in session.get_outputs()]
    simcc_x_ort, simcc_y_ort = session.run(None, {input_name: x.numpy()})
    print("onnxruntime outputs", output_names, simcc_x_ort.shape, simcc_y_ort.shape, flush=True)
    crop_xy, image_xy, scores = decode_simcc(simcc_x_ort, simcc_y_ort, center, scale)
    draw(crop, crop_xy, scores, work_dir / "bus_crop_keypoints.jpg")
    draw(image, image_xy, scores, work_dir / "bus_keypoints.jpg")
    keypoints = [
        {"name": n, "x": round(float(px), 1), "y": round(float(py), 1), "score": round(float(s), 3)}
        for n, (px, py), s in zip(COCO_NAMES, image_xy, scores, strict=True)
    ]

    # Step 4: ONNX -> torch.nn.Module. onnxslim fixes batch=1 and folds the Shape/Slice/
    # Concat/Reshape chains of the SimCC head into constants, which torch.export needs.
    from onnxslim import slim

    onnx_model = slim(onnx_model, input_shapes=[f"{input_name}:1,3,{INPUT_H},{INPUT_W}"])
    onnx.checker.check_model(onnx_model)
    simplified_path = work_dir / "rtmpose_body2d_static.onnx"
    onnx.save(onnx_model, str(simplified_path))
    simplified_ops = sorted({n.op_type for n in onnx_model.graph.node})
    print("onnxslim ops", simplified_ops, flush=True)
    patched_nodes = strip_empty_optional_inputs(onnx_model)
    print("stripped empty optional inputs on", len(patched_nodes), "nodes", sorted(set(patched_nodes)), flush=True)
    module = convert(onnx_model).eval()
    static_reshapes = staticize_reshapes(module)
    print("static reshapes", static_reshapes, "fx ops", sorted({type(m).__name__ for m in module.modules()}), flush=True)
    with torch.inference_mode():
        out_pt = module(x)
    out_pt = tuple(out_pt) if isinstance(out_pt, (tuple, list)) else (out_pt,)
    onnx2torch_diff = max(
        float(np.abs(out_pt[0].numpy() - simcc_x_ort).max()),
        float(np.abs(out_pt[1].numpy() - simcc_y_ort).max()),
    )
    print("onnx2torch max abs diff vs onnxruntime", onnx2torch_diff, flush=True)

    # Step 5: torch.export with a static input, save, reload, compare.
    ep = torch.export.export(module, (x,))
    pt2_path = work_dir / "rtmpose_body2d.pt2"
    torch.export.save(ep, str(pt2_path))
    reloaded = torch.export.load(str(pt2_path)).module()
    with torch.inference_mode():
        out_ep = reloaded(x)
    export_diff = max(float((a - b).abs().max()) for a, b in zip(out_pt, out_ep, strict=True))
    aten_ops = sorted({str(n.target) for n in ep.graph.nodes if n.op == "call_function"})
    print("torch.export reload max abs diff", export_diff, "ops", len(aten_ops), flush=True)

    # Step 6: XNNPACK lowering and ExecuTorch runtime.
    from executorch.backends.xnnpack.partition.xnnpack_partitioner import XnnpackPartitioner
    from executorch.devtools.backend_debug import get_delegation_info
    from executorch.exir import to_edge_transform_and_lower
    from executorch.runtime import Runtime

    start = time.perf_counter()
    edge = to_edge_transform_and_lower(ep, partitioner=[XnnpackPartitioner()])
    delegation = get_delegation_info(edge.exported_program().graph_module)
    program = edge.to_executorch()
    lower_seconds = time.perf_counter() - start
    pte_path = work_dir / "rtmpose_body2d_xnnpack.pte"
    pte_path.write_bytes(program.buffer)
    method = Runtime.get().load_program(str(pte_path)).load_method("forward")
    out_et = method.execute([x])
    times = []
    for _ in range(args.repeats):
        start = time.perf_counter()
        method.execute([x])
        times.append((time.perf_counter() - start) * 1000)
    xnnpack_diff = max(float((a - b).abs().max()) for a, b in zip(out_pt, out_et, strict=True))
    et_xy, _, _ = decode_simcc(out_et[0].numpy(), out_et[1].numpy(), center, scale)
    keypoint_pixel_diff = float(np.abs(et_xy - crop_xy).max())
    print("XNNPACK max abs diff", xnnpack_diff, "median ms", np.median(times), flush=True)
    print(delegation.get_summary(), flush=True)

    result = {
        "status": "passed" if onnx2torch_diff < 1e-3 and xnnpack_diff < 0.05 else "check",
        "model": VARIANTS[args.variant],
        "licence": "Apache-2.0 (OpenMMLab mmpose / mmdeploy SDK export, hosted for rtmlib)",
        "onnx_zip_url": url,
        "onnx_zip_sha256": sha256(zip_path),
        "onnx_sha256": sha256(onnx_path),
        "onnx_bytes": onnx_path.stat().st_size,
        "onnx_opset": [o.version for o in onnx_model.opset_import],
        "input": {"shape": [1, 3, INPUT_H, INPUT_W], "layout": "RGB", "mean": MEAN.tolist(), "std": STD.tolist()},
        "outputs": {"names": output_names, "simcc_x": list(simcc_x_ort.shape), "simcc_y": list(simcc_y_ort.shape)},
        "simcc_split_ratio": SIMCC_SPLIT_RATIO,
        "sample_image": SAMPLE_IMAGE,
        "person_box_xyxy": list(PERSON_BOX),
        "crop_center": center.tolist(),
        "crop_scale": scale.tolist(),
        "keypoints_image_px": keypoints,
        "onnxslim_static_onnx": str(simplified_path),
        "onnxslim_ops": simplified_ops,
        "onnx_graph_patch": f"removed trailing empty optional inputs on {len(patched_nodes)} nodes: {sorted(set(patched_nodes))}",
        "static_reshapes_replaced": static_reshapes,
        "onnx2torch_max_abs_diff": onnx2torch_diff,
        "pt2": str(pt2_path),
        "pt2_bytes": pt2_path.stat().st_size,
        "export_reload_max_abs_diff": export_diff,
        "aten_ops": aten_ops,
        "pte": str(pte_path),
        "pte_bytes": pte_path.stat().st_size,
        "lower_seconds": round(lower_seconds, 1),
        "xnnpack_max_abs_diff": xnnpack_diff,
        "xnnpack_keypoint_crop_pixel_diff": keypoint_pixel_diff,
        "xnnpack_median_forward_ms": round(float(np.median(times)), 2),
        "delegation": {
            "delegated_nodes": delegation.num_delegated_nodes,
            "non_delegated_nodes": delegation.num_non_delegated_nodes,
            "delegated_subgraphs": delegation.num_delegated_subgraphs,
            "non_delegated_ops": {
                op: counts.non_delegated
                for op, counts in delegation.delegation_by_operator.items()
                if counts.non_delegated
            },
        },
        "versions": {
            "python": platform.python_version(),
            "torch": torch.__version__,
            "executorch": version("executorch"),
            "onnx": onnx.__version__,
            "onnxruntime": ort.__version__,
            "onnx2torch": version("onnx2torch"),
            "platform": f"{platform.system()} {platform.machine()}",
        },
    }
    (work_dir / "result.json").write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "aten_ops"}, indent=1))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
