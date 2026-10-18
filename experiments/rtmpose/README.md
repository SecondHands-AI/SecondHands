# RTMPose as pure PyTorch, for ExecuTorch on the CPU and the Qualcomm NPU

This note records the working route for getting RTMPose (top-down 2D body pose, 17 COCO keypoints, SimCC head) into a `torch.nn.Module` without installing mmpose or mmcv, and the measured results on a Mac. The earlier attempt through `qai_hub_models[rtmpose-body2d]` failed because that wrapper imports mmpose at import time and mmpose's dependency chain does not build. This route avoids mmpose entirely by starting from the official ONNX export.

## Run

```
just smoke-rtmpose-onnx-executorch
# or: uv run --locked --script experiments/rtmpose_onnx_executorch.py --variant s
```

The script is [`experiments/rtmpose_onnx_executorch.py`](../rtmpose_onnx_executorch.py). It downloads only into the ignored `artifacts/rtmpose/` directory and writes `artifacts/rtmpose/result.json` with every number below. `--variant t` and `--variant m` select the tiny and medium checkpoints from the same release; only `s` has been run.

## The model

| Item | Value |
| --- | --- |
| Checkpoint | `rtmpose-s_simcc-body7_pt-body7_420e-256x192-acd4a1ef_20230504` (mmdeploy SDK ONNX, opset 11) |
| Source | `https://download.openmmlab.com/mmpose/v1/projects/rtmposev1/onnx_sdk/rtmpose-s_simcc-body7_pt-body7_420e-256x192-acd4a1ef_20230504.zip`, the file the `rtmlib` project downloads for its "balanced" body mode |
| Zip SHA-256 | `7673922e531014906ca4f0f239b7e233b740146a10b632deaa2a28d45470d802` |
| `end2end.onnx` SHA-256 | `9aeb635b83f86aea45cf45d85798f7eba1a162de8e0d721c44e54fe5eebaf47d` (21,890,172 bytes) |
| Licence | Apache-2.0 (OpenMMLab mmpose and mmdeploy; rtmlib is also Apache-2.0) |
| Input | `1x3x256x192` float32, RGB, `(pixel - mean) / std` with mean `[123.675, 116.28, 103.53]` and std `[58.395, 57.12, 57.375]`; the SDK `pipeline.json` says `to_rgb: true` |
| Outputs | `simcc_x` `(1, 17, 384)` and `simcc_y` `(1, 17, 512)` |

## Preprocessing and decode

The script uses the mmpose top-down convention: a person box (x1, y1, x2, y2) becomes a centre and a scale padded by 1.25 and widened to the 192:256 aspect ratio, and `cv2.warpAffine` maps that box to the 192x256 input. For `bus.jpg` (the public Ultralytics sample) the fixed hand box `(220, 408, 344, 860)` selects the standing man in the dark coat in the centre of the image.

SimCC decode: `argmax` along the last axis of `simcc_x` and `simcc_y`, divided by `simcc_split_ratio = 2.0`, gives keypoints in crop pixels; `crop_xy / (192, 256) * scale + center - scale / 2` maps them back to image pixels; the score is `min(max(simcc_x), max(simcc_y))`. The saved overlays `artifacts/rtmpose/bus_crop_keypoints.jpg` and `bus_keypoints.jpg` show all 17 points on that person: the nose at image pixel (291, 449) on his face, eyes and ears around the head, shoulders, elbows, wrists (left wrist at his chest, where he holds a phone), hips, knees, and ankles at the ground.

## ONNX to PyTorch

1. `onnxslim` fixes the batch dimension to 1 and folds the `Shape`/`Slice`/`Concat` chain of the SimCC head into constants; the static ONNX is saved as `artifacts/rtmpose/rtmpose_body2d_static.onnx`. (`onnxsim` was tried first but has no prebuilt macOS Python 3.12 wheel.)
2. Two `Clip` nodes encode an omitted optional `max` input as an empty string, which `onnx2torch` rejects as "dynamic min/max"; the script removes the trailing empty inputs, which is the equivalent ONNX encoding.
3. `onnx2torch.convert` produces the `torch.nn.Module` (19 ONNX op types: Add, Clip, Concat, Conv, Div, GlobalAveragePool, HardSigmoid, MatMul, MaxPool, Mul, ReduceSum, Relu, Reshape, Sigmoid, Split, Sqrt, Squeeze, Transpose, Unsqueeze).
4. One `OnnxReshape` node is replaced with a static reshape because onnx2torch's forward branches on the constant shape tensor's values, which `torch.export` rejects as data dependent.

Max abs difference of the two SimCC outputs, PyTorch versus onnxruntime: `1.35e-05`.

## torch.export and ExecuTorch

`torch.export.export(module, (x,))` with a static `(1, 3, 256, 192)` input succeeds; the graph contains only aten ops (add, cat, clamp, clip, conv2d, div, matmul, max_pool2d, mean, mul, permute, relu, reshape, sigmoid, split_with_sizes, sqrt, squeeze, sum, unsqueeze, plus getitem). `torch.export.save` writes `artifacts/rtmpose/rtmpose_body2d.pt2` (22.8 MB); reloading it in the same process reproduces the outputs exactly (max abs diff 0.0).

XNNPACK lowering with `to_edge_transform_and_lower` and `XnnpackPartitioner` writes `artifacts/rtmpose/rtmpose_body2d_xnnpack.pte` (21.9 MB) in 5.6 s. Delegation: 7 XNNPACK subgraphs, 202 delegated nodes, 26 left on the portable CPU operators (15 getitem, 4 expand_copy, 2 sum, 2 split_with_sizes_copy, 2 squeeze_copy, 1 unsqueeze_copy; the non-getitem ones are the attention and head glue of the CSPNeXt backbone and SimCC head). ExecuTorch Python runtime on the Mac: max abs diff versus PyTorch `1.42e-05`, decoded keypoints identical to the pixel, median forward 6.7 ms over 10 runs (Apple Silicon CPU; this is not a laptop or NPU number).

Versions: Python 3.12.15, torch 2.14.1, torchvision 0.29.1, executorch 1.5.1, onnx 1.23.2, onnxruntime 1.31.0, onnx2torch 1.5.15, onnxslim 0.1.98, on Darwin arm64; the full set is in `result.json` and the script's `.lock` file.

## Next step on the laptop

1. Copy `artifacts/rtmpose/rtmpose_body2d.pt2` from the Mac to `experiments\qnn\artifacts\qnn\rtmpose_body2d.pt2` on the Windows ARM64 laptop.
2. In the same environment as `export_gesture.py` (torch 2.14.1+cpu, executorch 1.5.1 with the QNN backend, QAIRT 2.37.0.250724), run `python experiments\qnn\export_rtmpose_qnn.py` from `experiments\qnn\`. The script is [`experiments/qnn/export_rtmpose_qnn.py`](../qnn/export_rtmpose_qnn.py); it loads the `.pt2` with `torch.export.load`, lowers `ep.module()` with `QcomChipset.SC8380XP` and `generate_htp_compiler_spec(use_fp16=True)`, prints the lowered graph and the number of delegate calls versus CPU nodes, and writes `rtmpose/rtmpose_qnn.pte` plus `input_0.raw`, `reference.raw` (simcc_x then simcc_y, flattened float32), and `input_list.txt` for the QNN runner.
3. Compare the NPU output with `reference.raw` and record the laptop timing in the Wiki; nothing here is an NPU result yet.

## NPU result on the laptop, 2026-10-18

`export_rtmpose_qnn.py` lowered the `.pt2` for SC8380XP in FP16: one QNN delegate call, zero CPU nodes, 12.2 MB `.pte`. `qnn_executor_runner.exe --model_path rtmpose_qnn.pte --input_list_path input_list_real.txt --output_folder_path out_real --iteration 50 --warm_up 5`, run from the model's folder, took 0.80 ms per inference. Decoded keypoints on the sample crop: mean 1.21 px and max 4.55 px from PyTorch, 15 of 17 joints within 2 px. The runner reads the input list relative to the working directory.
