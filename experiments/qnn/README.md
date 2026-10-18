# Qualcomm NPU export recipe (ExecuTorch QNN backend, Snapdragon X Elite)

These files are the working recipe that lowered a small PyTorch classifier to the Snapdragon X Elite NPU (Hexagon HTP) through ExecuTorch 1.5.1 and ran it on the hackathon laptop on 2026-10-17. They were copied unchanged from the operator's checkout on the laptop, where the full toolchain lives under `artifacts\qnn\` (ignored by Git, about 3 GB with the SDK). Keep this folder small: scripts and results only, never the SDK, binaries, or `.pte` files.

## What is proven

[`gesture-export-result.json`](gesture-export-result.json) records the run: the Qualcomm MediaPipe hand-gesture embedder and classifier (two `(1, 64)` float inputs, one `(1, 8)` output) exported with `QcomChipset.SC8380XP`, HTP compiler spec `use_fp16=True`, QNN build `v2.37.0.250724`, torch `2.14.1+cpu` on `win-arm64`, giving one QNN delegate and zero CPU compute nodes in a 370,304-byte `.pte`. Inference through the native runner measured 1.418 ms (`inference_speed.txt` on the laptop). An ETDump trace exists beside it.

## The pieces on the laptop (not in Git)

| Path under `artifacts\qnn\` | Purpose |
| --- | --- |
| `qairt\2.37.0.250724\` | Qualcomm AI Runtime SDK, downloaded per [`sdk-download.json`](sdk-download.json) (1.35 GB zip, checksum recorded) |
| `python-arm64\python.exe`, `aot-python\executorch\` | Native ARM64 CPython 3.12 with ExecuTorch 1.5.1 and the Qualcomm ahead-of-time backend (`PyQnnManagerAdaptor.cp312-win_arm64.pyd`) built from source; [`arm64-requirements.txt`](arm64-requirements.txt) pins numpy and the ARM64 torch wheel |
| `runtime\qnn_executor_runner.exe`, `runtime\qnn_executorch_backend.dll` | ExecuTorch runner with the QNN backend for Windows ARM64, plus the MSVC runtime DLLs |
| `build-stream\` | CMake build of [`qnn_stream.cpp`](qnn_stream.cpp), a minimal native process that loads a `.pte` and streams inputs and outputs over stdin and stdout for a Python host; built by [`build-stream.ps1`](build-stream.ps1) with [`CMakeLists.txt`](CMakeLists.txt) |
| `gesture\`, `repro\` | The exported `.pte`, raw inputs, reference output, ETDump, and logs |

The ahead-of-time export runs **natively on ARM64** on the laptop, which contradicts the earlier assumption in the tech stack that export had to run under x64 emulation. The x64 Tier 0 environment and this ARM64 toolchain are separate Python installs; do not mix them.

## How to export another model

[`export_gesture.py`](export_gesture.py) is the template. The only model-specific parts are the import of the model class, loading its weights, and the example inputs. For a new model:

1. Put the model class in a sibling file (see [`gesture_model.py`](gesture_model.py) for a plain `torch.nn.Module` with the MediaPipe wrapper's preprocessing moved outside the graph).
2. Copy `export_gesture.py`, change the model construction and `inputs`, keep `QcomChipset.SC8380XP` and `use_fp16=True`, and write the `.pte` plus `input_*.raw` and `reference.raw`.
3. Run it with the ARM64 Python on the laptop from the `artifacts\qnn\` folder: `python-arm64\python.exe export_<model>.py`.
4. Check the log for the number of QNN delegates and CPU nodes; every CPU node is an operator the HTP rejected.
5. Validate on the NPU: `runtime\qnn_executor_runner.exe --model_path <model>.pte --input_list_path input_list.txt --output_folder_path out` and compare `out\Result_0\output_0_0.raw` with `reference.raw`.

Two models are planned through this recipe for the demonstration: the 5xSTS phase classifier (System 1 model, a small MLP over a window of normalised keypoints, same input shape class as the gesture model) and, time-boxed, RTMPose-t from `qai_hub_models[rtmpose-body2d]` installed into the ARM64 Python. Results go on the experiments page under a dated heading. Keep Windows account names and SDK credentials out of these files.
