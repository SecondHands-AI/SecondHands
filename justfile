[windows]
set shell := ["powershell.exe", "-NoLogo", "-NoProfile", "-Command"]

# List the available tasks.
default:
    @just --list

# Install the Mac development environment, including PyTorch and UI dependencies.
setup: setup-python setup-ui

# Install Python dependencies with the optional PyTorch extra.
setup-python:
    uv sync --locked --extra pytorch

# Check PyTorch with a small CPU tensor calculation.
smoke-python:
    uv run --locked --extra pytorch python -c "import torch; print(torch.tensor([1, 2]) * 2)"

# Export and verify an untrained model with ExecuTorch 1.5.1 on the Mac CPU.
smoke-executorch:
    uv run --locked --script experiments/executorch_cpu_smoke.py

# Export YOLO11n-pose to an ExecuTorch XNNPACK .pte and compare it with PyTorch on the CPU.
smoke-yolo-pose-executorch:
    uv run --locked --script experiments/yolo_pose_executorch.py yolo11n-pose.pt 640

# Convert the official RTMPose-s ONNX to pure PyTorch, save a .pt2 for the NPU, and check an XNNPACK .pte on the CPU.
smoke-rtmpose-onnx-executorch:
    uv run --locked --script experiments/rtmpose_onnx_executorch.py --variant s

# Install the locked UI dependencies.
setup-ui:
    bun install --cwd ui --frozen-lockfile

# Rebuild docs/app/, the static Pages replay and camera-mode build of the tracker UI.
[unix]
pages-app:
    bash scripts/build_pages_app.sh

# Start the UI development server; stop it with Ctrl+C.
dev-ui:
    bun run --cwd ui dev

# Serve docs/ at http://127.0.0.1:8000/, stopping whatever already listens on port 8000.
[unix]
serve-docs:
    @lsof -ti tcp:8000 -sTCP:LISTEN | xargs kill 2>/dev/null || true
    npx --yes serve -l tcp://127.0.0.1:8000 docs

[windows]
serve-docs:
    netstat -ano | Select-String ':8000\s.*LISTENING' | ForEach-Object { ($_.Line.Trim() -split '\s+')[-1] } | Sort-Object -Unique | ForEach-Object { Stop-Process -Id $_ -Force }
    npx.cmd --yes serve -l tcp://127.0.0.1:8000 docs

# Stream this machine's CPU, memory, GPU and NPU use to the docs pages on ws://127.0.0.1:8790/stats, stopping whatever already listens on port 8790.
[unix]
stats-server:
    @lsof -ti tcp:8790 -sTCP:LISTEN | xargs kill 2>/dev/null || true
    @test -d scripts/stats-server/node_modules || npm ci --prefix scripts/stats-server --no-audit --no-fund
    node scripts/stats-server/server.mjs

[windows]
stats-server:
    netstat -ano | Select-String ':8790\s.*LISTENING' | ForEach-Object { ($_.Line.Trim() -split '\s+')[-1] } | Sort-Object -Unique | ForEach-Object { Stop-Process -Id $_ -Force }
    if (-not (Test-Path scripts/stats-server/node_modules)) { npm.cmd ci --prefix scripts/stats-server --no-audit --no-fund }
    node scripts/stats-server/server.mjs

# Install MediaPipe dependencies alongside the Mac PyTorch environment.
setup-vision:
    uv sync --locked --extra pytorch --extra vision

# Run the Python baseline tests; local-model integration is opt-in.
test-vision:
    uv run --locked --extra vision pytest -q

# Download the official MediaPipe model bundles to local artifacts.
download-mediapipe-models:
    uv run --locked --extra vision python -m secondhands.recognition download-models

# Recognize faces and hand gestures in a local image.
recognize-image image:
    uv run --locked --extra vision python -m secondhands.recognition image {{quote(image)}}

# Preview a bounded camera run; results are printed as JSON lines.
recognize-camera:
    uv run --locked --extra vision python -m secondhands.recognition camera --camera-index 0 --max-frames 300 --preview

# Export YOLO11n-pose to artifacts/yolo-pose/ for the perception module (same script as the smoke check).
download-pose-model: smoke-yolo-pose-executorch

# Run pose perception on an image or video file (command: image or video); one JSON line per frame.
recognize-pose command path *args:
    uv run --locked --extra vision --extra pose python -m secondhands.perception {{command}} {{quote(path)}} {{args}}

# Run pose perception on a bounded camera run; one JSON line per frame.
recognize-pose-camera *args:
    uv run --locked --extra vision --extra pose python -m secondhands.perception camera --camera-index 0 --max-frames 300 {{args}}

# Replay a keypoint JSONL (from recognize-pose video ...) or a video through the analysis engine.
replay-keypoints path *args:
    uv run --locked --extra vision --extra pose python -m secondhands.analysis replay {{quote(path)}} {{args}}

# Build the phase-classifier dataset from rule labels on the recordings under videos/ (artifacts/phase-dataset/).
phase-dataset *args:
    uv run --locked --extra vision --extra dashboard --extra pose python experiments/phase_classifier/make_dataset.py {{args}}

# Train the phase MLP, print held-out accuracy per recording, save artifacts/phase-classifier/phase_mlp.pt.
phase-train *args:
    uv run --locked --extra vision --extra dashboard --extra pose python experiments/phase_classifier/train.py {{args}}

# Export the phase MLP (the committed models/phase_mlp/phase_mlp.pt unless `just phase-train` made a newer one)
# to artifacts/phase-classifier/phase_mlp_xnnpack.pte, which the live tracker loads; part of setup-dashboard.
phase-export-xnnpack *args:
    uv run --locked --extra vision --extra dashboard --extra pose python experiments/phase_classifier/export_xnnpack.py {{args}}

# Install the local dashboard API and recognition dependencies.
# Install the local dashboard API, tracker, and recognition dependencies.
setup-dashboard:
    uv sync --locked --extra pytorch --extra vision --extra dashboard --extra pose
    bun install --cwd ui --frozen-lockfile
    just phase-export-xnnpack

# Run the local camera API with the tracker; use dev-ui in a second terminal.
# SECONDHANDS_API_PORT (default 8765), SECONDHANDS_POSE_MODEL (the .pte path), and
# SECONDHANDS_DB_PATH (default data/secondhands.sqlite) are read from the environment.
# For the NPU: SECONDHANDS_POSE_BACKEND=executorch-qnn-rtmpose with SECONDHANDS_QNN_SDK,
# SECONDHANDS_QNN_STREAM_EXE, and SECONDHANDS_RTMPOSE_PTE (see the Mac and Snapdragon runbook).
dev-api:
    uv run --locked --extra vision --extra dashboard --extra pose python -m secondhands.api

# Check Python behavior and the React dashboard, transport, types, and build.
test-dashboard:
    uv run --locked --extra vision --extra dashboard --extra pose pytest -q
    bun run --cwd ui test
    bun run --cwd ui build

# Explicit downloads use pinned revisions and separate dependency environments.
download-model-samples:
    uv run --locked python -c "from secondhands.recognition.decision_experiments import download_samples; download_samples()"

download-laya:
    uv run --locked --with-editable . --script experiments/laya_vision.py download

download-mapika:
    uv run --locked --with-editable . --script experiments/mapika_vision.py download

download-smolvlm:
    uv run --locked --with-editable . --script experiments/smolvlm.py download

# Run static-image experiments; model files must already be downloaded.
recognize-laya image:
    uv run --locked --with-editable . --script experiments/laya_vision.py run {{quote(image)}}

recognize-mapika image:
    uv run --locked --with-editable . --script experiments/mapika_vision.py run {{quote(image)}}

recognize-smolvlm image:
    uv run --locked --with-editable . --script experiments/smolvlm.py run {{quote(image)}}

# Smoke checks use two public samples; they are not accuracy benchmarks.
test-laya: download-model-samples
    uv run --locked --with-editable . --script experiments/laya_vision.py run artifacts/portrait.jpg artifacts/thumb_up.jpg --output artifacts/results/laya-hand.json

test-mapika: download-model-samples
    uv run --locked --with-editable . --script experiments/mapika_vision.py run artifacts/portrait.jpg artifacts/thumb_up.jpg --output artifacts/results/mapika-hand.json

test-smolvlm: download-model-samples
    uv run --locked --with-editable . --script experiments/smolvlm.py run artifacts/portrait.jpg artifacts/thumb_up.jpg --output artifacts/results/smolvlm-hand.json

test-decision-models: test-laya test-mapika test-smolvlm
