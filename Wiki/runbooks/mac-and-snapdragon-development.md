# Develop on the Mac and run on the Snapdragon PC

Use this runbook to work on SecondHands from the Mac and run the same source on the Windows ARM64 Snapdragon PC. The user requested this workflow explanation as a runbook on 2026-10-16. The Mac setup is verified; the PC setup and T3 connection remain untested because the device is first available at the hackathon.

The application has a Python MediaPipe face/hand baseline and a connected React exploration dashboard. Backend/trigger tests, frontend transport tests, public-image inference, and the stopped browser UI have been checked on the Mac. A physical camera, participant recognition accuracy, and Windows execution remain untested. [Project direction](../project.md#development-setup) owns package responsibilities, [observed dashboard checks](../experiments-before-saturday.md#dashboard-implementation-observations) own verification results, and [the task plan](../plan.md) owns work status.

## What is shared between machines

Use one Git repository with a separate checkout on each computer. Git transfers the Python source, UI source, configuration, lockfiles, and Wiki. Each machine installs and runs its own environment from that checkout.

- [`src/secondhands/`](../../src/secondhands/__init__.py) contains the shared Python source.
- [`pyproject.toml`](../../pyproject.toml) defines Python dependencies and tools; [`uv.lock`](../../uv.lock) records resolved dependency versions and platform packages.
- [`ui/`](../../ui/package.json) contains the React source and frontend configuration; its [`bun.lock`](../../ui/bun.lock) records frontend dependencies.
- `.venv`, `node_modules`, local recordings under `data/`, and model files under `artifacts/` stay local and are ignored by Git. Recreate environments on each machine instead of copying them.

The source can be shared while installed packages differ by operating system and processor. A lockfile records dependencies; it does not prove that every dependency or hardware backend works on both machines. Keep required platform differences in configuration and small runtime-specific modules within the same repository.

## Prerequisites

Both machines need Git, access to the SecondHands remote, and [uv](https://docs.astral.sh/uv/getting-started/installation/). [`.python-version`](../../.python-version) selects Python 3.12. UI development also needs [Bun 1.4.3](https://bun.com/docs/installation), as recorded in [`ui/package.json`](../../ui/package.json). The task shortcuts use [just](https://just.systems/); it is installed on the Mac.

Bun replaces pnpm for the UI. Use the committed Bun lockfile; do not maintain a second package-manager lockfile. The scripts explicitly use the Bun runtime for Vite, TypeScript, and Vitest. Run tests with `bun run --cwd ui test`, not `bun test`, because the project uses Vitest. [Bun 1.4.3 publishes Windows ARM64 and Apple Silicon packages](https://github.com/oven-sh/bun/releases/tag/bun-v1.4.3); only the Mac execution is verified here. This does not resolve the Python ARM64 limits below.

Run the commands below from the checkout's root directory unless a step says otherwise. The Git examples assume the current project branch, `main`.

## Try the existing scaffold on the Mac

The Mac already has this checkout. The user confirmed on 2026-10-16 that Python setup, the tensor smoke command, the original pnpm UI installation, and Vue startup worked. The later [React/Bun checks](../experiments-before-saturday.md#react-and-bun-migration-observations) verify the replacement UI tooling. The root [`justfile`](../../justfile) keeps the same shortcut names and now uses Bun for UI commands. Install the Python/PyTorch and UI dependencies, then run the CPU check:

```sh
just setup
just smoke-python
```

Expected smoke-command output: `tensor([2, 4])`. This checks PyTorch execution, not gesture recognition or accelerator use. The optional extra contains PyTorch and torchvision. `just setup-python` and `just setup-ui` run the two installations independently; `just` lists the available tasks. The base `uv sync --locked` installs the Python package and development tools without requiring the PyTorch extra.

Start the UI:

```sh
just dev-ui
```

Open the development URL printed by Vite. This now displays the exploration dashboard. Its camera controls also need the Python service described below. Stop the development server with Ctrl+C when finished.

MediaPipe is installed through the optional `vision` extra; the local service adds the `dashboard` extra. Pretrained decision-model candidates are not installed. ExecuTorch has a separate isolated smoke environment described below; it is not an application dependency. The [model references](../references/models/index.md) own the candidate details.

## Run the live exploration dashboard

From the repository root on the Mac, install the dashboard environment and download the models if absent:

```sh
just setup-dashboard
just download-mediapipe-models
```

Start the Python service in one terminal:

```sh
just dev-api
```

Start React in a second terminal:

```sh
just dev-ui
```

Open `http://127.0.0.1:5173`. Vite uses fixed port 5173 and proxies `/api` to Python on `127.0.0.1:8765`. Both services bind to loopback. Stop an existing process using one of those ports before starting another copy. This local setup does not configure remote access to the Snapdragon PC.

1. Leave camera index 0 initially and select **Start camera**. Allow camera access for the terminal/Python process if macOS asks. The browser does not open the camera itself. Start defaults to observation without simulated actions.
2. Inspect the matching image, landmarks, facial blendshape measurements, hand categories, and task times. The view is unmirrored. Use one participant; hand commands require exactly one detected hand.
3. Choose a mapping and signals under **Compose a command**, then apply the experiment settings. Modes are face, hand, either, combined, and hand-hold followed by a new face cue. Activation/release scores are one shared threshold pair across selected cues.
4. For calibration, collect 30 valid neutral frames, then 30 deliberate frames. Required visibility follows the mapping. Collection disables simulation. A suggested range appears only when the deliberate minimum exceeds the neutral maximum by at least 0.1; this is an experiment heuristic, not measured reliability. Copy a suggestion into the draft and review it before applying. Applying settings clears the collected measurements and pending evidence.
5. To test commands, explicitly check **Enable simulated commands when applying** and apply the settings. Accepted commands toggle the virtual lamp. Watch candidate, confirmation, cancellation, and release events in the recent history. No physical actuator is connected.
6. Use **Freeze current observation for comparison** to retain one image and its existing MediaPipe results while live processing continues. This does not run additional models. The three remaining candidates are labeled not integrated.
7. Select **Stop** to close the session and clear its frames, calibration, and pending commands. Close both terminal services with Ctrl+C when finished. Native work already in progress must finish before its resources can close; a blocked OS camera driver cannot be forcibly interrupted by this worker.

Session data stays in memory; no recording or calibration file is saved. Reopening the session resets simulation to observation. Settings, numerical defaults, and calibration suggestions are exploration tools, not approved demonstration acceptance criteria. [The design](../design/recognition-and-triggers.md) owns the exact state and scheduling behavior.

## Run MediaPipe face and hand recognition

From the repository root on the Mac:

```sh
just setup-vision
just download-mediapipe-models
just recognize-camera
```

The download recipe fetches versioned Face Landmarker and Gesture Recognizer bundles from Google's model storage, verifies their SHA-256 checksums, and stores them under ignored `artifacts/mediapipe/`. Downloads are explicit; inference does not silently fetch models. The asset URLs and checksums are owned by [`recognition/assets.py`](../../src/secondhands/recognition/assets.py).

The camera recipe uses camera index 0, enables a local OpenCV preview, and stops after at most 300 frames. Press `q` in the preview or Ctrl+C to stop earlier. OS camera permission may be needed. This CLI uses a separate local window; use the dashboard procedure above for React results. No recording is saved automatically.

For an image, pass the path to an existing local file; files containing people or personal observations belong outside Git:

```sh
just recognize-image data/example.jpg
```

`data/example.jpg` is an example path, not a supplied fixture. For a bounded headless camera run or a different camera index, use the CLI directly:

```sh
uv run --locked --extra vision python -m secondhands.recognition camera --camera-index 0 --max-frames 100
```

Each subcommand accepts `--model-dir`; its default is `artifacts/mediapipe`. `image` uses independent image inference, while `camera` uses synchronous video tracking with increasing timestamps. JSON lines go to stdout; native model diagnostics can appear on stderr. Face output contains landmarks and named facial blendshape scores. Hand output contains landmarks, handedness, and gesture categories. An empty detection is an empty array, not a command. Array positions are not persistent person or hand identities.

The JSON `timing_ms.face` and `timing_ms.hand` fields cover the synchronous model calls; `timing_ms.total` is their sum. Camera capture, RGB conversion, loading, result conversion, JSON serialization, and display are excluded. These are inference timings, not end-to-end response latency or evidence of intent. See [the baseline observations](../experiments-before-saturday.md#mediapipe-baseline-observations) for the actual image checks and test limits.

## Run the other three image models

These are local image experiments for Laya Vision 201M, Mapika Decider 2B Vision, and SmolVLM-500M-Instruct. They use PyTorch and Transformers, not ExecuTorch. They do not yet supply results to the live dashboard. See [the recorded observations](../experiments-before-saturday.md#decision-model-image-observations) before interpreting the output.

From the repository root, download the public sample images and pinned model weights once:

```sh
just download-model-samples
just download-laya
just download-mapika
just download-smolvlm
```

The model downloads require internet access and several gigabytes of disk space. The scripts use a repository-local Hugging Face cache under ignored `artifacts/huggingface/hub/`. The download commands disable the optional Xet transfer path by default because it stalled during the first Mac setup. A failed download is not a successful model test; rerun its download command before inference.

Run each model on the same public portrait and thumb-up images:

```sh
just test-laya
just test-mapika
just test-smolvlm
```

Or run all three sequentially with `just test-decision-models`. Each command asks which hand gesture is visible, with five supplied choices, and saves JSON under ignored `artifacts/results/`. The choices include another hand pose and no visible hand, so the portrait's resting hands need not be forced into a command gesture. Each image receives one initial request and three measured repeat requests. These few requests are installation and output checks, not a recognition benchmark.

For your own local image, use `just recognize-laya data/example.jpg`, `just recognize-mapika data/example.jpg`, or `just recognize-smolvlm data/example.jpg`. The file must exist. Personal images and recordings must remain outside Git.

To change the question and choices, use the script directly. For example:

```sh
uv run --locked --with-editable . --script experiments/laya_vision.py run artifacts/portrait.jpg artifacts/thumb_up.jpg --question "Which visible facial movement is present?" --choice "smiling" --choice "mouth open" --choice "neutral expression" --choice "no visible face" --output artifacts/results/laya-face.json
```

Use `experiments/mapika_vision.py` or `experiments/smolvlm.py` for the same question with another model. Include every choice with a separate `--choice`; provide two to 32 distinct choices. These labels describe visible features, not emotions or intentional commands.

Each script has its own inline dependencies and adjacent `.py.lock`. `--with-editable .` also installs the local SecondHands package into that isolated script environment. This keeps the models' different Transformers versions separate from the MediaPipe application environment. Do not combine these dependency sets into the root environment merely to run an experiment.

Inference reads cached weights with Hugging Face offline mode enabled. uv may still need internet access to install a missing script dependency. The default `--device auto` selects Apple Metal through PyTorch MPS when available, otherwise CPU. To request a fresh CPU process, append `--device cpu` to a direct script invocation. A failed MPS run does not silently retry on CPU. Mac execution does not establish Windows ARM64 or Qualcomm NPU support.

JSON records model and code revisions, runtime versions, selected device and dtype, input checksums, outputs, loading time, and synchronized request timings. Request timing includes preprocessing and output decoding but excludes file reading and model loading. Peak process resident memory is not a complete measurement of GPU or system memory. Laya and Mapika return option probabilities; these are not calibrated intent scores. SmolVLM returns generated text; `exact_choice` is null unless that text matches a supplied choice. A nonmatching answer must not be converted into a command.

## Run the ExecuTorch CPU smoke check

From the repository root on the Mac:

```sh
just smoke-executorch
```

This runs `uv run --locked --script experiments/executorch_cpu_smoke.py`. The script's inline dependency metadata and adjacent `.py.lock` select an isolated environment with ExecuTorch 1.5.1 and PyTorch 2.14.1. uv installs missing packages on first use. The root application `.venv`, `pyproject.toml`, and `uv.lock` are not changed by this command.

Expected final JSON includes `status: passed`, `backend: ["XnnpackBackend"]`, and `samples_checked: 12`. Native diagnostics can appear before the JSON. The script checks an untrained network on synthetic inputs; it is not a recognition demo. It writes `artifacts/executorch/synthetic_head_xnnpack.pte`, loads that file through ExecuTorch, and fails if its outputs disagree with PyTorch or its XNNPACK delegate is absent.

The command was exercised on the Mac on 2026-10-16. See [the exact observation](../experiments-before-saturday.md#executorch-cpu-smoke-observation) and [the runtime design](../design/runtime-stack.md) for evidence limits and the different Qualcomm deployment path. Do not use this CPU artifact as a claimed Snapdragon NPU model.

## Run the YOLO pose ExecuTorch export check

From the repository root:

```sh
just smoke-yolo-pose-executorch
```

This runs `uv run --locked --script experiments/yolo_pose_executorch.py yolo11n-pose.pt 640`. The script's inline metadata and adjacent `.py.lock` select an isolated environment with Ultralytics, ExecuTorch 1.5.1, and CPU-only PyTorch 2.14.1 from the PyTorch CPU package index, which also carries native Windows ARM64 PyTorch wheels. The root application environment is not changed. The first run downloads the pretrained `yolo11n-pose.pt` weights, which Ultralytics distributes under AGPL-3.0, and a public sample image into ignored `artifacts/yolo-pose/`.

The script exports the model with Ultralytics' ExecuTorch integration, predicts the sample image through PyTorch and through the exported `.pte`, and then feeds one identical letterboxed tensor through the PyTorch model and the ExecuTorch Python runtime. Expected final JSON includes `status: passed`, a `raw_max_abs_diff` well below `0.05`, and equal person counts. The prediction-level `max_keypoint_pixel_diff` can be tens of pixels because Ultralytics letterboxes the PyTorch model to a rectangular input and the exported model to a fixed square; it is not an export error on its own. Results are also written to ignored `artifacts/results/yolo-pose-executorch.json`.

Pass another Ultralytics pose checkpoint or input size as arguments, for example `uv run --locked --script experiments/yolo_pose_executorch.py yolo26n-pose.pt 320`. Timings are CPU timings on the running machine. See [the recorded observation](../experiments-before-saturday.md#yolo-pose-executorch-export-observation) and [the tech stack](../design/tech-stack.md#perception-pose-estimation) for what this does and does not establish. On the Snapdragon laptop, run it from x64 Python under emulation until a native ExecuTorch runtime is built; the ExecuTorch Python package has no Windows ARM64 wheel.

## Prepare the Snapdragon checkout at the hackathon

Clone the same repository on the PC, then enter that checkout:

```sh
git clone https://github.com/davidmoshal/SecondHands.git
cd SecondHands
uv sync --locked
uv run --locked python -c "import platform, secondhands; print(platform.system(), platform.machine())"
```

The final command checks that the Python package imports and reports the execution platform. It does not load a recognition model. These PC commands are a procedure to test, not recorded successful results. `just setup` and `just setup-python` include the PyTorch extra, so use the base commands above until its Windows execution path is established. If dependencies cannot be installed, record the failing package and interpreter architecture before changing the environment.

Install the UI dependencies on the PC only if building or running the UI there. With just installed, use `just setup-ui` and `just dev-ui`. The justfile selects PowerShell on Windows; this setting and the recipes remain untested on the PC. Do not copy the Mac's `node_modules` or `.venv`.

## Set up Tier 0 on the Snapdragon laptop

[`scripts/laptop-setup.ps1`](../../scripts/laptop-setup.ps1) reproduces the Tier 0 steps of [brief B6](../design/implementation-briefs.md#b6--tier-0-environment-on-the-laptop) in one run. It records the machine facts (Windows build, OS and process architecture, CPU, RAM, free disk), installs the tools that are missing under `C:\sh\tools` (uv, an x64 CPython 3.12 managed by uv, the x64 build of `just`, and the x64 build of Bun), clones or updates `C:\sh\SecondHands`, then runs `uv sync --locked --extra vision --extra dashboard`, an interpreter check, `just test-vision`, `just smoke-executorch`, `just smoke-yolo-pose-executorch`, and `bun install --cwd ui --frozen-lockfile`. Every command's output, a transcript, and a summary JSON with the timings land under `C:\sh\runs\<initials>\`. The script never opens the camera. Tier 0 uses x64 Python under emulation because ExecuTorch and OpenCV publish no Windows ARM64 wheels ([package availability](../design/tech-stack.md#runtime-on-the-snapdragon-laptop)).

Run it on the laptop from any checkout, for example a scratch clone, in a local PowerShell or over SSH from [the Tailscale session](#access-the-snapdragon-laptop-over-tailscale). Git must already be installed.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\laptop-setup.ps1 -Root C:\sh -Initials <initials>
```

Flags: `-DryRun` prints the plan and the machine facts without installing or downloading anything; `-SkipYolo` skips the YOLO export check and its 500 MB environment; `-SkipUi` skips Bun; `-NoPersist` leaves the user's PATH and `UV_PYTHON` unchanged; `-Branch` checks out a branch under test. Without `-NoPersist`, the script adds the tool folders to the user PATH and sets the user environment variable `UV_PYTHON=cpython-3.12-windows-x86_64-none`, so that every later `uv` command in a new terminal, including the `just` recipes and the per-script experiment environments, uses the x64 interpreter. Both changes are visible and reversible in Windows' environment-variable settings. The Python environment is the checkout's `.venv`, uv's default, rather than the `C:\sh\envs\x64` folder proposed in [the team workflow](team-workflow.md#sharing-the-one-snapdragon-laptop); the steward confirms the final layout.

Status: executed on the laptop step by step over SSH on 2026-10-17; numbers and findings are in [the Snapdragon observation](../experiments-before-saturday.md#tier-0-on-the-snapdragon-laptop-observation). The script's own end-to-end run on the laptop is still to do. On 2026-10-17 it also passed every step on the steward's x64 Windows workstation ([observation](../experiments-before-saturday.md#tier-0-setup-rehearsal-on-windows-x64-observation)). The 60-second live run with `just recognize-pose` in brief B6 waits for brief C1.

**Laptop quirks and fixes.** Over SSH, uv's venv launcher cannot start (Windows error 448 on uv's junction directory); create the venv with `<x64 python>\python.exe -m venv .venv` before `uv sync`, which the script does automatically when `SSH_CONNECTION` is set or `-StdlibVenv` is given, and run the two smoke scripts from standard-library venvs under `C:\sh\envs\` built from `uv export --frozen --script <script> --format requirements-txt`. The ExecuTorch Windows wheel ships no `flatc`; the script installs flatbuffers 24.3.25 under `C:\sh\tools\flatc` and sets `FLATC_EXECUTABLE`. winget does not run over SSH; Bun and `just` come from release zips. Stop servers you started over SSH by their port.

## Send changes between machines

1. On the Mac, edit and test the intended change. Review `git status`, stage the intended files, and commit them.
2. Push the commit from the Mac:

   ```sh
   git push origin main
   ```

3. In the PC's checkout, pull the same branch and update its environment:

   ```sh
   git pull --ff-only origin main
   uv sync --locked
   ```

4. Run the relevant commands on the PC and inspect its output. If UI dependencies changed and the UI is used there, run `bun install --cwd ui --frozen-lockfile` there too.

The PC command above updates the base Python environment. Enable an optional model extra only after establishing a supported execution path on that machine. If a pull refuses because of local changes or branch divergence, reconcile those changes before continuing; preserve work on both machines.

If editing on the PC, commit and push there, then pull on the Mac. Use separate branches when both machines are making changes concurrently. After pulling on the Mac, use `uv sync --locked --extra pytorch` to retain its PyTorch development environment.

## Access the Snapdragon laptop over Tailscale

Tailscale is a mesh virtual private network: each signed-in device gets a private address and a MagicDNS name that only members of the same tailnet can reach. The user reported on 2026-10-17 that Tailscale is installed on the Dell Snapdragon laptop and that its MagicDNS name is `qcworkshop27.tail2122cc.ts.net`. That name resolves only for devices signed in to the same tailnet; it is not a public address. The name is recorded because the user supplied it for team use; keep the tailnet's user accounts, authentication keys, and Windows account names out of Git.

Tailscale's built-in SSH server runs only on Linux and on macOS with the open-source `tailscaled` variant, so it cannot accept connections on the Windows laptop ([Tailscale SSH documentation](https://tailscale.com/kb/1193/tailscale-ssh)). Use Tailscale for the network path and Windows' own OpenSSH Server for the shell. Remote Desktop also works over the same path when a graphical window is needed, such as a camera viewer.

**One-time setup on the laptop**, in an administrator PowerShell, following [Microsoft's OpenSSH guide](https://learn.microsoft.com/en-us/windows-server/administration/openssh/openssh_install_firstuse):

```powershell
Get-WindowsCapability -Online | Where-Object Name -like 'OpenSSH*'
Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0
Start-Service sshd
Set-Service -Name sshd -StartupType 'Automatic'
Get-NetFirewallRule -Name 'OpenSSH-Server-In-TCP'
tailscale status
```

The firewall rule is created by the installation and allows inbound port 22; Tailscale traffic arrives on the laptop's Tailscale interface, so no router or public port is opened. `tailscale status` should list the laptop as online with the name above. Optionally set PowerShell as the default SSH shell so `just` and `uv` behave as in a local terminal:

```powershell
New-ItemProperty -Path 'HKLM:\SOFTWARE\OpenSSH' -Name DefaultShell -Value 'C:\Program Files\PowerShell\7\pwsh.exe' -PropertyType String -Force
```

Use the installed PowerShell path on that machine; Windows PowerShell 5.1 is at `C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe`.

**On each Mac**, install Tailscale from [the download page](https://tailscale.com/download) or `brew install --cask tailscale`, sign in to the same tailnet, then check reachability and connect:

```sh
tailscale status
tailscale ping qcworkshop27.tail2122cc.ts.net
ssh <windows-account>@qcworkshop27.tail2122cc.ts.net
```

Replace `<windows-account>` with the laptop's Windows user name; a Microsoft-account sign-in uses the short local name shown by `whoami` on the laptop, and the password is the account password. Accept the host key on first connection. To stop typing the password, note that `ssh-copy-id` does not work against Windows OpenSSH; instead append your Mac public key to `C:\ProgramData\ssh\administrators_authorized_keys` for administrator accounts or `C:\Users\<account>\.ssh\authorized_keys` for standard accounts, as the Microsoft guide describes.

**Run SecondHands commands remotely.** After connecting, change to the laptop's checkout and use the same commands as the [Snapdragon checkout procedure](#prepare-the-snapdragon-checkout-at-the-hackathon). To view the laptop's dashboard in a Mac browser, forward the two loopback ports when connecting:

```sh
ssh -L 5173:127.0.0.1:5173 -L 8765:127.0.0.1:8765 <windows-account>@qcworkshop27.tail2122cc.ts.net
```

Then start `just dev-api` and `just dev-ui` in that session and open `http://localhost:5173` on the Mac. The services bind to loopback on the laptop and allow the `http://localhost:5173` origin, so forwarding keeps the existing security settings; nothing is exposed on the tailnet beyond SSH. The camera is the laptop's; the browser only displays results.

**Other useful routes.** Remote Desktop: enable it in Windows Settings under System, Remote Desktop, then connect with Microsoft Remote Desktop on the Mac to `qcworkshop27.tail2122cc.ts.net`. Files: `scp file <windows-account>@qcworkshop27.tail2122cc.ts.net:C:/Users/<account>/` or Tailscale's Taildrop. VS Code Remote SSH works against Windows OpenSSH hosts and gives an editor on the laptop's checkout. Tailscale Funnel, which publishes a service to the public internet, is not needed and should stay off.

**Before leaving the laptop unattended.** Tailscale on Windows disconnects when the user signs out unless it is set to run unattended, and a laptop that sleeps is unreachable. On the laptop, before walking away:

1. In the Tailscale tray menu, open Preferences and turn on **Run unattended**. Confirm the device still shows as connected.
2. Keep the laptop on mains power and stop it sleeping, in an administrator PowerShell:

   ```powershell
   powercfg /change standby-timeout-ac 0
   powercfg /change hibernate-timeout-ac 0
   powercfg /change monitor-timeout-ac 10
   powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0
   powercfg /setactive SCHEME_CURRENT
   Get-Service sshd | Select-Object Status, StartType
   tailscale ip -4
   ```

   The lid-action value `0` means closing the lid does nothing. `sshd` must show `Running` and `Automatic`. Note the Tailscale IPv4 address as a fallback in case MagicDNS does not resolve from a new network.
3. Lock the screen (Windows key + L) rather than signing out. Signing out ends any running dashboard.
4. Leave the camera connected and the USB cable seated; a reconnect cannot be done remotely.

**Two-minute test from the Mac before you go**, while still on site, then again from home:

```sh
tailscale status | grep -i qcworkshop27
tailscale ping qcworkshop27.tail2122cc.ts.net
ssh <windows-account>@qcworkshop27.tail2122cc.ts.net "hostname; uv --version; git -C C:/sh/SecondHands log --oneline -1"
ssh -L 5173:127.0.0.1:5173 -L 8765:127.0.0.1:8765 <windows-account>@qcworkshop27.tail2122cc.ts.net
```

The first three commands should return the device as online, a ping round trip, and the hostname with the checkout's latest commit; adjust the checkout path if the steward chose another. The last command opens the forwarded session for the dashboard. From home, the Mac must be signed in to the same tailnet; if `tailscale ping` fails but `tailscale status` lists the laptop as offline, the laptop slept or Tailscale stopped, and someone on site has to wake it. The hosted development session used for this documentation runs outside the tailnet and cannot perform this test; only a tailnet member's computer can.

**Verified on 2026-10-17.** The steward's Mac connected over Tailscale with key-based SSH, forwarded 5173 and 8765 to the laptop's dashboard, and the laptop answered `tailscale ping` in 10 to 95 ms. Findings worth knowing before you connect: the laptop account used is an administrator and the SSH server's administrators rule is active, so a key must go into `C:\ProgramData\ssh\administrators_authorized_keys` from an elevated PowerShell, and a key in the account's own `.ssh\authorized_keys` is ignored; the key file can be moved to the laptop with Taildrop (`tailscale file cp <file> qcworkshop27:` from the Mac, it lands in Downloads); the Windows SSH server does not forward the Mac's SSH agent, so clone with credentials on the laptop or copy a `git bundle` over `scp`; an alias in `~/.ssh/config` with `LocalForward` lines makes the connection one word; a server started over SSH keeps running after the session closes, so stop what you start. Tools are installed per Windows account; a second SSH account on the laptop does not see them. Reconnection after a laptop restart is not yet observed. Keep account names and keys out of Git.

## Run PC commands through T3

Install T3 and configure the chosen coding-agent provider on the PC. Connect the Mac to that PC environment through T3 Connect or network pairing, following [T3's remote-access instructions](https://github.com/pingdotgg/t3code/blob/main/docs/user/remote-access.md). The documented automatic desktop-managed SSH setup targets Linux and Apple Silicon Mac hosts; use the Windows installation and pairing route for this PC.

A command started in the PC's T3 environment executes on the PC, using its checkout, Python environment, files, and available hardware. A command started in the Mac environment executes on the Mac. Confirm the selected environment and working directory before running commands.

The local application now has Python capture frames and run inference, with React displaying that process's results. A remote application connection still needs separate configuration and device verification; opening a dashboard page on the Mac alone does not select the PC's camera. The current services bind to loopback and permit local Vite browser origins only.

## Windows ARM64 compatibility limit

The repository's lockfile was inspected on 2026-10-16. Its PyTorch 2.14.1 and torchvision 0.29.1 entries contain CPython 3.12 packages for macOS ARM64 and Windows x64, but no matching native Windows ARM64 wheels. A wheel is a prebuilt Python package. This is a finding about the current lockfile, not a claim that no alternative distribution exists.

A later index check on 2026-10-17 found native Windows ARM64 PyTorch 2.14.1 CPU wheels on the PyTorch package index, but no Windows ARM64 wheel for ExecuTorch 1.5.1 or OpenCV; see [the package availability table](../design/tech-stack.md#runtime-on-the-snapdragon-laptop). The Mac PyTorch extra is therefore verified only on the Mac. A supported Windows inference runtime or an x64 Python environment under emulation remains an investigation; neither path has been verified for SecondHands. Do not treat the Mac installation as proof of Windows or Qualcomm NPU support. The [Compute Track summary](../hackathon-compute.md#compute-deployment-and-verification) owns the supplied ExecuTorch baseline procedure. [SH-Q-001](../project.md#sh-q-001--model-and-runtime-selection) remains open for model and runtime selection.

## Run RTMPose on the NPU in the tracker

The pose backend `executorch-qnn-rtmpose` runs RTMPose-s on the Snapdragon NPU (Hexagon HTP). The ExecuTorch Python runtime cannot load the Qualcomm delegate on Windows ARM64, so the backend starts the native stream process `secondhands_qnn_stream.exe` (built by `experiments/qnn/build-stream.ps1` from `qnn_stream.cpp` on the laptop branch) as a child, hands it the `rtmpose_qnn.pte` once, and exchanges one `(1, 3, 256, 192)` float32 tensor and the two SimCC output tensors per frame over the process's standard input and output. The backend code is `src/secondhands/perception/executorch_qnn_rtmpose.py`; the SimCC decoding is `src/secondhands/perception/rtmpose_decode.py`. RTMPose is a top-down model without a person detector, so the backend crops the frame itself: the `--roi` region when one is given, else the previous frame's joints padded by 1.25 like mmpose, else the middle 60 % of the frame; after 10 frames with a mean joint score below 0.3 it returns to the default crop.

The process needs the Qualcomm AI Runtime SDK libraries on `PATH` and the DSP skeleton folder in `ADSP_LIBRARY_PATH`; the backend sets both from the SDK root. The process is started with the model's folder as its working directory, because the runner resolves files relative to it. Its standard error goes to `data/qnn_stream.log`.

| Variable | Meaning | Default |
| --- | --- | --- |
| `SECONDHANDS_POSE_BACKEND` | Backend name for the service: `executorch-qnn-rtmpose` | `executorch-xnnpack` |
| `SECONDHANDS_QNN_SDK` | Qualcomm AI Runtime SDK root, the folder that contains `lib\aarch64-windows-msvc` and `lib\hexagon-v73\unsigned` | `artifacts/qnn/qairt/2.37.0.250724` |
| `SECONDHANDS_QNN_STREAM_EXE` | The native stream process; `qnn_executorch_backend.dll` must be next to it or on `PATH` | `artifacts/qnn/build-stream/secondhands_qnn_stream.exe` |
| `SECONDHANDS_RTMPOSE_PTE` | The RTMPose-s QNN `.pte` (input `(1, 3, 256, 192)`, outputs `(1, 17, 384)` and `(1, 17, 512)`) | `artifacts/qnn/rtmpose/rtmpose_qnn.pte` |

`SECONDHANDS_POSE_MODEL`, when set, overrides the `.pte` path for this backend too. On the laptop, in PowerShell from the checkout, with the paths adjusted to where the SDK, the build, and the model live:

```powershell
$env:SECONDHANDS_POSE_BACKEND = "executorch-qnn-rtmpose"
$env:SECONDHANDS_QNN_SDK = "artifacts\qnn\qairt\2.37.0.250724"
$env:SECONDHANDS_QNN_STREAM_EXE = "artifacts\qnn\build-stream\secondhands_qnn_stream.exe"
$env:SECONDHANDS_RTMPOSE_PTE = "artifacts\qnn\rtmpose\rtmpose_qnn.pte"
just recognize-pose-camera --backend executorch-qnn-rtmpose --max-frames 100
just dev-api
```

The first command prints one JSON line per frame with `"runtime": "executorch-qnn-htp"` and `"model": "rtmpose-s"`; `inference_ms` there is the round trip through the pipes, not the forward time alone. The second starts the service for `just dev-ui`; the Clinic view's runtime badge shows the same runtime name. The same variables work with `uv run --locked --extra vision pytest -q tests/test_qnn_rtmpose.py`, whose last test runs on the NPU only when the stream process and `.pte` exist and skips otherwise. This is a procedure to test on the laptop, not a recorded result: on 2026-10-18 the `.pte` ran through `qnn_executor_runner.exe` at 0.80 ms per inference with keypoints within 1.2 px of PyTorch, and the Python backend was verified on the Mac only against a fake stream process that speaks the same protocol.

## Run the System 1 phase classifier in the tracker

For the chair-stand protocols (`5xsts`, `cs-30`) the tracker can run the System 1 phase classifier (a small MLP over one-second windows of pose features, `src/secondhands/analysis/phase_classifier.py`) beside the rules; it never changes counts or times, the Clinic view shows its label, confidence, agreement with the rules, runtime (NPU or CPU), and milliseconds, and the stored summary and export gain `classifier_agreement`, `classifier_median_ms`, and `classifier_model`. `just setup-dashboard` now ends with `just phase-export-xnnpack`, which writes `artifacts/phase-classifier/phase_mlp_xnnpack.pte` from the committed `models/phase_mlp/phase_mlp.pt`; the service loads that file by default when it exists and runs without the classifier otherwise. `SECONDHANDS_PHASE_CLASSIFIER` names another XNNPACK `.pte`, or `off` to disable it. On the laptop, `SECONDHANDS_PHASE_CLASSIFIER_BACKEND=qnn` runs it on the NPU instead, through a second `secondhands_qnn_stream.exe` process beside RTMPose's, with `SECONDHANDS_PHASE_PTE` naming the QNN `.pte` from `experiments/phase_classifier/export_phase_qnn.py` (default `artifacts/qnn/phase/phase_qnn.pte`, input 1 x 180 float32, output 1 x 5 logits) and the same `SECONDHANDS_QNN_SDK` and `SECONDHANDS_QNN_STREAM_EXE` as above; its standard error goes to `data/qnn_phase_stream.log`. A model that fails to load shows one non-fatal error and the session continues with the rules alone. In PowerShell: `$env:SECONDHANDS_PHASE_CLASSIFIER_BACKEND = "qnn"; $env:SECONDHANDS_PHASE_PTE = "artifacts\qnn\phase\phase_qnn.pte"; just dev-api`. The NPU path was verified on the Mac only against a fake stream runner.

## Show hardware stats in the docs pages

The viewer pages under `docs/` can show the CPU, memory, GPU and NPU utilization of the machine running the stats server; [the design page](../design/hardware-stats.md) explains the values and the window. On the machine to measure, from the repository root:

```sh
just stats-server
```

The task stops whatever listens on port 8790, installs the server's `ws` package into `scripts/stats-server/node_modules` the first time, and serves `ws://127.0.0.1:8790/stats` until Ctrl+C. Open a viewer page from this computer, for example through `just serve-docs` at `http://127.0.0.1:8000/live.html`, and click the bar-chart icon at the top left. On Windows the task needs an administrator account or a member of "Performance Monitor Users" to read the counters.

To see the Snapdragon laptop's values on a Mac, run `just stats-server` in the laptop's checkout, then forward the port from the Mac and open the pages there:

```sh
ssh -L 8790:127.0.0.1:8790 <windows-account>@qcworkshop27.tail2122cc.ts.net
```

A server started over SSH keeps running after the session closes; stop it afterwards. While the tunnel holds port 8790 on the Mac, `just stats-server` on the Mac would stop it.

## Check a change

For Python package changes, run the relevant behavior tests when present, plus:

```sh
uv run --locked ruff check src
uv run --locked ruff format --check src
uv build
```

For UI changes:

```sh
bun run --cwd ui test
bun run --cwd ui build
```

Run the Python baseline tests with `just test-vision`. The real-model integration test is opt-in and requires downloaded bundles. On the Mac, enable it with:

```sh
SECONDHANDS_TEST_MODELS=artifacts/mediapipe uv run --locked --extra vision pytest -q
```

For the complete dashboard checks, including the React interaction and transport tests and production build:

```sh
SECONDHANDS_TEST_MODELS=artifacts/mediapipe just test-dashboard
```

The environment variable uses Mac shell syntax. These checks use mocked capture and public image inputs; they do not open a physical camera. API tests skip when the optional dashboard dependencies are not installed.

The earlier Mac [setup verification](../project.md#setup-verification) covers packaging, a PyTorch CPU calculation, lint, formatting, and the UI production build. The [MediaPipe observations](../experiments-before-saturday.md#mediapipe-baseline-observations) record the later model checks. Neither establishes personalized recognition accuracy, real-camera operation, remote connectivity, or Windows execution.
