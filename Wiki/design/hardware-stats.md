# Laptop hardware stats in the browser

**Status:** experiment built and observed on 2026-10-18 at the user's request. The Snapdragon laptop streams its CPU, memory, GPU and NPU utilization to a browser once a second. The code lives in a separate local repository on the laptop, `C:\sh\hwstats`, outside this repository; no code in this repository changes. The standalone page [`docs/hwstats.html`](../../docs/hwstats.html) shows the stats; no existing page includes them yet.

## Requirement

The user asked for four values, CPU, NPU, GPU and memory, every second, shown in the existing pages with the stats.js panels known from three.js examples. Constraints from the same request: minimal code installed on the laptop, none in the existing repository code, no other metrics, and no artificial CPU, GPU or NPU load while building or testing it. Two other developers use the laptop's shared checkout at the same time, so the experiment must not touch `C:\sh\SecondHands`.

## Where the four values come from

Windows performance counters supply all four. Task Manager reads the same counter sets.

| Value | Counter | Reported as |
| --- | --- | --- |
| CPU | `\Processor(_Total)\% Processor Time` | percent |
| Memory | `\Memory\Available MBytes`, against the installed memory | percent in use |
| GPU | `\GPU Engine(*)\Utilization Percentage` on the Adreno adapter | percent of the busiest engine type |
| NPU | `\GPU Engine(*)\Utilization Percentage` on the Hexagon adapter | percent of its single engine |

The NPU appears in the `GPU Engine` set because Windows drives it as a compute-only adapter. Each instance name carries a process id, an adapter LUID, an engine number, and an engine type, for example `pid_6904_luid_0x00000000_0x0000e443_phys_0_eng_0_engtype_compute`. On this laptop (Windows 11 25H2, build 26200.9711) the counters show three adapters: one with 3D, video, and compute engines (the Adreno X1-85 GPU), one with only a `compute` engine (the Hexagon NPU), and one with thirteen 3D engines and no load, which the sampler ignores. The sampler identifies the NPU as the adapter whose only engine type is `compute` and the GPU as the adapter with video engines, because LUIDs are assigned at boot and can change after a restart. Like Task Manager, an adapter's utilization is the busiest engine type, summed over processes.

**Evidence.** On 2026-10-18, before the constraint against load was stated, the team's RTMPose `.pte` ran for a few seconds through `qnn_executor_runner.exe`; the compute-only adapter read 100 % for the runner's own process id and returned to 0 % when it stopped. The GPU value has been observed only at idle (0 %). Idle samples through the finished stream read about 1 % CPU, 37 % memory, 0 % GPU and 0 % NPU.

**Permission.** Reading these counters needs an administrator account or membership of the built-in "Performance Monitor Users" group. From the laptop's non-administrator SSH account, `typeperf` and `Get-Counter` report "No valid counters", and `Get-NetTCPConnection` fails with "Access denied" for the same reason.

## Why no npm package

A desk review before the experiment found no npm package that reports an NPU on Windows. `systeminformation` covers CPU and memory, and its GPU utilization field depends on `nvidia-smi`, so it does not apply to the Adreno GPU ([graphics documentation](https://systeminformation.io/graphics.html)). A Microsoft answer describes NPU utilization as performance-counter data grouped by adapter, with the NPU adapter found through DXCore enumeration ([Microsoft Q&A](https://learn.microsoft.com/en-us/answers/questions/1692325/how-to-programatically-get-npu-utilization-using-c)); it does not name the counter set, which the observation above identifies as `GPU Engine` on this laptop. The engine-type rule above replaces DXCore and so avoids native code. The counters are read with PowerShell's `Get-Counter`, and each call is a new query that expands the wildcard again, so engines of processes that start later are included.

## Design

```
sampler.ps1 --JSON lines--> server.mjs --WebSocket /stats--> hwstats.js + stats.min.js in each page
```

| File in `C:\sh\hwstats` | Role |
| --- | --- |
| `sampler.ps1` | Calls `Get-Counter` in a loop and prints one JSON line per sample |
| `server.mjs` | Node `http` server with the `ws` package on `127.0.0.1:8790`; starts the sampler when the first browser connects, stops it when the last one leaves, sends each line to every browser, and serves the three browser files |
| `hwstats.js` | Browser script: connects, reconnects every 2 s, draws four stats.js panels in a floating window that opens from an icon at the top left, dims them while disconnected, and dispatches each sample as a `hwstats` window event |
| `index.html` | Demonstration page that includes the two scripts and prints the latest sample |
| `stats.min.js` | mrdoob's stats.js 0.17.0, MIT licence, copied from its npm package |

Each message is one JSON object: `{"t":1792315778735,"cpu":0.6,"mem":37.2,"gpu":0,"npu":0}`. `t` is the sample time in Unix milliseconds; the four values are percentages with one decimal. A value is `null` if its adapter has no engine instances at that moment. The panels use `Stats.Panel` directly, one per value with a 0 to 100 scale, rather than the cycling `Stats` box. `hwstats.js` redraws each panel's label row as `CPU 12%`, because `Stats.Panel` always labels a value with its observed range, as in `12 CPU (0-30)`. A small bar-chart icon at the top left opens a floating window that grows out of it; the window's `×` shrinks it back into the icon. The window starts closed. Dragging anywhere on the window except its buttons moves it, and it stays inside the browser window. Its title bar has a connection dot, green while connected, and `−` and `+` buttons that change the panel size in steps of 0.5 from 1 to 4; size 2 is 160 by 96 pixels per panel with 18-pixel text, and the optional `data-scale` attribute sets the starting size. Whether the window is open, the size, and the position are kept in the browser's `localStorage` for the site, so they carry over between pages and reloads; two open tabs share the setting. To keep the text sharp at any size, `hwstats.js` raises `window.devicePixelRatio` by the size factor only while it creates the panels, then restores it; a size change rebuilds the panels, which restarts their graphs. `package.json` lists `ws` and `stats.js`; `node_modules` is not committed.

Any other page loads both scripts from the stats server, so each script has one copy, in the laptop repository:

```html
<script src="http://127.0.0.1:8790/stats.min.js"></script>
<script src="http://127.0.0.1:8790/hwstats.js"></script>
```

`hwstats.js` then connects to `/stats` on the same server. If the server or the tunnel is down, the two scripts fail to load and the page works without the panels. A page that hosts its own copies instead sets `data-url="ws://127.0.0.1:8790/stats"` on the second tag.

## Running and viewing

On the laptop, from an administrator account, start `node server.mjs` in `C:\sh\hwstats`. From a Mac, forward the port and open the page:

```sh
ssh -L 8790:127.0.0.1:8790 <windows-account>@qcworkshop27.tail2122cc.ts.net
```

Then open `http://127.0.0.1:8790/`. A server started this way keeps running after the SSH session closes; stop it afterwards. On 2026-10-18 the page loaded in Chrome on the Mac through this tunnel and drew the four panels. The first sample arrived 1.5 s after connecting and later samples about every 1.07 s, because `Get-Counter` measures over a one-second interval. After the browser disconnected, no sampler process remained. The same day, [`docs/hwstats.html`](../../docs/hwstats.html), served by Python's `http.server` on another local port, loaded both scripts and the stream from the server through the tunnel and drew the panels; when the laptop server was stopped, the page reported that no sample had arrived for 5 seconds and the panels dimmed.

## Limits

- The cadence is about 1.07 s, not exactly one second.
- The adapter rule depends on this laptop's engine types; another machine, or a driver update, can change them.
- The GPU value under load, and the sampler's own CPU cost, have not been measured.
- An https page from the public internet, such as GitHub Pages, that opens `ws://127.0.0.1` can trigger Chrome's Local Network Access permission prompt. Pages served from `localhost` or `127.0.0.1` are not affected.

## Next step

Decide which existing pages include the two script tags. Where the server code lives permanently has not been decided; until then it stays in the laptop repository. The GitHub Pages copy of `docs/hwstats.html` has not been tried against the tunnel.
