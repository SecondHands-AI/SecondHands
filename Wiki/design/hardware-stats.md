# Hardware stats in the browser

**Status:** built on 2026-10-18 at the user's request. A small Node server, [`scripts/stats-server`](../../scripts/stats-server/), streams the CPU, memory, GPU and NPU utilization of the machine it runs on to the docs pages once a second, and [`docs/js/hwstats.js`](../../docs/js/hwstats.js) shows them as stats.js panels in a floating window. The viewer pages include it. Observed on the Mac with this repository's code, and on the Snapdragon laptop with the earlier separate copy described under [History](#history); this repository's code has not yet run on the laptop. Commands are in [the runbook](../runbooks/mac-and-snapdragon-development.md#show-hardware-stats-in-the-docs-pages).

## Requirement

The user asked for four values, CPU, NPU, GPU and memory, every second, shown in the docs pages with the stats.js panels known from three.js examples, and no other metrics. Later requests on the same day: a floating window that opens from an icon at the top left and closes back into it; larger panels with `−` and `+`; dragging the window; the server code in this repository with the browser script under `docs/js/`; the viewer pages instrumented; Mac support; `just` tasks for Mac and Windows; and, without a server, only the icon, with an alert on click that names the `just` task. No artificial CPU, GPU or NPU load was to be created while building or testing it.

## Where the values come from

**Windows.** Performance counters supply all four; Task Manager reads the same counter sets.

| Value | Counter | Reported as |
| --- | --- | --- |
| CPU | `\Processor(_Total)\% Processor Time` | percent |
| Memory | `\Memory\Available MBytes`, against the installed memory | percent in use |
| GPU | `\GPU Engine(*)\Utilization Percentage` on the Adreno adapter | percent of the busiest engine type |
| NPU | `\GPU Engine(*)\Utilization Percentage` on the Hexagon adapter | percent of its single engine |

The NPU appears in the `GPU Engine` set because Windows drives it as a compute-only adapter. Each instance name carries a process id, an adapter LUID, an engine number, and an engine type, for example `pid_6904_luid_0x00000000_0x0000e443_phys_0_eng_0_engtype_compute`. On the laptop (Windows 11 25H2, build 26200.9711) the counters show three adapters: one with 3D, video, and compute engines (the Adreno X1-85 GPU), one with only a `compute` engine (the Hexagon NPU), and one with thirteen 3D engines and no load, which the sampler ignores. The sampler identifies the NPU as the adapter whose only engine type is `compute` and the GPU as the adapter with video engines, because LUIDs are assigned at boot and can change after a restart. Like Task Manager, an adapter's utilization is the busiest engine type, summed over processes. The counters are read with PowerShell's `Get-Counter`; each call is a new query that expands the wildcard again, so engines of processes that start later are included.

**Permission on Windows.** Reading these counters needs an administrator account or membership of the built-in "Performance Monitor Users" group. From the laptop's non-administrator SSH account, `typeperf` and `Get-Counter` report "No valid counters", and `Get-NetTCPConnection` fails with "Access denied" for the same reason.

**macOS.** CPU comes from Node's per-core time counters. Memory in use follows Activity Monitor's "Memory Used": active, inactive, speculative, wired and compressed pages, less purgeable and file-backed pages, from `vm_stat`. macOS's own "free percentage" from `memory_pressure` counts reclaimable memory as free, so it reads far lower. The GPU value is "Device Utilization %" from the `IOAccelerator` entry in `ioreg`, which needs no administrator rights. The Apple Neural Engine has no utilization figure readable without administrator rights, so the NPU is reported as `null` and shown as `NPU n/a`. On other systems the server reports CPU and memory only.

**Evidence.** On 2026-10-18, before the constraint against load was stated, the team's RTMPose `.pte` ran for a few seconds through `qnn_executor_runner.exe` on the laptop; the compute-only adapter read 100 % for the runner's own process id and returned to 0 % when it stopped. Laptop idle samples read about 1 % CPU, 37 % memory, 0 % GPU and 0 % NPU, about every 1.07 s, because `Get-Counter` measures over a one-second interval. On an M3 Max Mac, `just stats-server` sent samples such as `{"cpu":16.4,"mem":61.1,"gpu":5,"npu":null}` once a second.

## Why no npm package

A desk review found no npm package that reports an NPU on Windows. `systeminformation` covers CPU and memory, and its GPU utilization field depends on `nvidia-smi`, so it does not apply to the Adreno GPU ([graphics documentation](https://systeminformation.io/graphics.html)). A Microsoft answer describes NPU utilization as performance-counter data grouped by adapter, with the NPU adapter found through DXCore enumeration ([Microsoft Q&A](https://learn.microsoft.com/en-us/answers/questions/1692325/how-to-programatically-get-npu-utilization-using-c)); it does not name the counter set, which the observation above identifies as `GPU Engine` on the laptop. The engine-type rule replaces DXCore and so avoids native code. The only package used is `ws`, for the WebSocket server.

## Design

```
sampler (PowerShell on Windows, in-process on macOS) --> server.mjs --ws://127.0.0.1:8790/stats--> docs/js/hwstats.js + stats.min.js in each page
```

| File | Role |
| --- | --- |
| [`scripts/stats-server/server.mjs`](../../scripts/stats-server/server.mjs) | Node server with the `ws` package on `127.0.0.1:8790`, path `/stats`; starts sampling when the first page connects, stops when the last one leaves, and sends each sample to every page |
| [`scripts/stats-server/sampler-windows.ps1`](../../scripts/stats-server/sampler-windows.ps1) | Windows sampler: calls `Get-Counter` in a loop and prints one JSON line per sample |
| [`docs/js/hwstats.js`](../../docs/js/hwstats.js) | Browser script that draws the panels in the floating window |
| [`docs/js/stats.min.js`](../../docs/js/stats.min.js) | mrdoob's stats.js 0.17.0, MIT licence, copied from its npm package |
| [`docs/hwstats.html`](../../docs/hwstats.html) | Standalone page with the window, the latest sample, and connection instructions |

Each message is one JSON object: `{"t":1792318229943,"cpu":16.4,"mem":61.1,"gpu":5,"npu":null}`. `t` is the sample time in Unix milliseconds; the four values are percentages with one decimal, or `null` when the machine has no reading for them.

**The window.** A small bar-chart icon at the top left opens a floating window that grows out of it; the window's `×` shrinks it back into the icon. Dragging anywhere on the window except its buttons moves it, and it stays inside the browser window. Its title bar has a connection dot, green while connected, and `−` and `+` buttons that change the panel size in steps of 0.5 from 1 to 4; size 2, the default, is 160 by 96 pixels per panel with 18-pixel text. Whether the window is open, the size, and the position are kept in the browser's `localStorage` for the site, so they carry over between pages and reloads; two open tabs share the setting. The panels use `Stats.Panel` directly, one per value with a 0 to 100 scale, in the order CPU, GPU, NPU, memory. `hwstats.js` redraws each panel's label row as `CPU 12%`, or `NPU n/a`, because `Stats.Panel` always labels a value with its observed range, as in `12 CPU (0-30)`. To keep the text sharp at any size, it raises `window.devicePixelRatio` by the size factor only while it creates the panels, then restores it; a size change rebuilds the panels, which restarts their graphs.

**Without a server.** Only the icon shows. Clicking it tries once more, then shows an alert: "Stats server not connected. Run the just task: just stats-server", with a note about forwarding port 8790 for the laptop. Pages served from this computer (`localhost` or `127.0.0.1`) connect on load; pages served from elsewhere, such as GitHub Pages, connect only when the icon is clicked, so visitors get no connection attempts or permission prompts unless they ask. A page that never reached a server does not retry by itself. After a connection drops, the panels dim and the page retries after 2 s, doubling the wait up to 30 s; a window that was open reopens when the server returns.

**Instrumented pages.** The pages with a camera, video, or animated viewer load the two scripts with paths relative to the page: [`live.html`](../../docs/live.html), [`companion.html`](../../docs/companion.html), [`console.html`](../../docs/console.html), [`5xsts/patient.html`](../../docs/5xsts/patient.html), and [`5xsts/clinician.html`](../../docs/5xsts/clinician.html), plus [`hwstats.html`](../../docs/hwstats.html). Adding the window to another page takes the same two `<script>` tags before `</body>`. The optional `data-url` attribute on the `hwstats.js` tag changes the WebSocket address, and `data-scale` the starting size.

**Observed on 2026-10-18 on the Mac.** With `just stats-server` running and `docs/` served by Python's `http.server`, all six pages mounted the window, connected, and drew four panels; `hwstats.html` showed CPU 12 %, MEM 62 %, GPU 0 % and NPU n/a. With the server stopped, `live.html` showed only the icon, a click produced the alert, and no further connection attempts appeared in 12 seconds. `companion.html` logs "Cannot access 'C' before initialization" with or without these scripts.

## Limits

- The Windows cadence is about 1.07 s, not exactly one second.
- The Windows adapter rule depends on the laptop's engine types; another machine, or a driver update, can change them.
- The GPU value under load, and the sampler's own CPU cost, have not been measured on either platform.
- This repository's server has not run on the laptop yet; the Windows sampler is the one observed there in the separate copy.
- An https page from the public internet, such as GitHub Pages, that opens `ws://127.0.0.1` after a click can trigger Chrome's Local Network Access permission prompt; this has not been tried.
- `just stats-server` stops whatever listens on port 8790 first, including an SSH tunnel that forwards that port.

## History

The first version was built the same day as an experiment in a separate local repository on the laptop, `C:\sh\hwstats`, with its own demonstration page served by the stats server; it was pushed to the private repository `SecondHands-AI/hwstats` at the user's request. This repository's `scripts/stats-server` and `docs/js` supersede it.
