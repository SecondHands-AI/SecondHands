// Streams this machine's CPU, memory, GPU and NPU utilization, in percent, to the docs pages
// over a WebSocket at ws://127.0.0.1:8790/stats, one sample a second. Windows reads all four from
// performance counters (sampler-windows.ps1); macOS reads CPU, memory and GPU, and reports the NPU
// as null because the Neural Engine has no unprivileged utilization figure. Loopback only; view a
// remote machine through an SSH tunnel. Sampling runs only while a page is connected.
import { execFile, spawn } from 'node:child_process'
import { createServer } from 'node:http'
import os from 'node:os'
import { dirname, join } from 'node:path'
import { createInterface } from 'node:readline'
import { fileURLToPath } from 'node:url'
import { promisify } from 'node:util'
import { WebSocketServer } from 'ws'

const HOST = '127.0.0.1'
const PORT = Number(process.env.STATS_SERVER_PORT || 8790)
const here = dirname(fileURLToPath(import.meta.url))
const run = promisify(execFile)
const percent = (v) => (v == null || !Number.isFinite(v) ? null : Math.round(Math.min(100, Math.max(0, v)) * 10) / 10)

// CPU busy share since the previous call, from the per-core time counters.
let previousCpu = cpuTimes()
function cpuTimes() {
  let idle = 0
  let total = 0
  for (const { times } of os.cpus()) {
    for (const v of Object.values(times)) total += v
    idle += times.idle
  }
  return { idle, total }
}
function cpuPercent() {
  const now = cpuTimes()
  const busy = 1 - (now.idle - previousCpu.idle) / (now.total - previousCpu.total || 1)
  previousCpu = now
  return busy * 100
}

// macOS: memory in use the way Activity Monitor counts it (app, wired and compressed memory),
// and the GPU's "Device Utilization %" from the IOAccelerator registry entry.
async function sampleMac() {
  const [vm, io] = await Promise.all([run('vm_stat'), run('ioreg', ['-r', '-d', '1', '-w', '0', '-c', 'IOAccelerator'])])
  const pages = (label) => Number(new RegExp(`${label}:\\s+(\\d+)`).exec(vm.stdout)?.[1] || 0)
  const pageSize = Number(/page size of (\d+)/.exec(vm.stdout)?.[1] || 4096)
  const used = pages('Pages active') + pages('Pages inactive') + pages('Pages speculative') + pages('Pages wired down') +
    pages('Pages occupied by compressor') - pages('Pages purgeable') - pages('File-backed pages')
  const gpus = [...io.stdout.matchAll(/"Device Utilization %"=(\d+)/g)].map((m) => Number(m[1]))
  return { cpu: cpuPercent(), mem: (100 * used * pageSize) / os.totalmem(), gpu: gpus.length ? Math.max(...gpus) : null, npu: null }
}

// Other systems: CPU and memory only.
async function sampleGeneric() {
  return { cpu: cpuPercent(), mem: 100 * (1 - os.freemem() / os.totalmem()), gpu: null, npu: null }
}

// Starts sampling and calls send(line) with one JSON line per sample; returns a stop function.
function startSampling(send) {
  if (process.platform === 'win32') {
    let child
    let stopped = false
    const start = () => {
      child = spawn('powershell.exe', ['-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', join(here, 'sampler-windows.ps1')],
        { stdio: ['ignore', 'pipe', 'inherit'], windowsHide: true })
      createInterface({ input: child.stdout }).on('line', (line) => { if (line.startsWith('{')) send(line) })
      child.on('exit', () => { if (!stopped) setTimeout(start, 2000) })
    }
    start()
    return () => { stopped = true; child.kill() }
  }
  const sample = process.platform === 'darwin' ? sampleMac : sampleGeneric
  cpuPercent()
  let busy = false
  const timer = setInterval(async () => {
    if (busy) return
    busy = true
    try {
      const s = await sample()
      send(JSON.stringify({ t: Date.now(), cpu: percent(s.cpu), mem: percent(s.mem), gpu: percent(s.gpu), npu: percent(s.npu) }))
    } catch (error) {
      console.error(`stats sample failed: ${error.message}`)
    } finally {
      busy = false
    }
  }, 1000)
  return () => clearInterval(timer)
}

const http = createServer((req, res) => {
  res.writeHead(200, { 'content-type': 'text/plain; charset=utf-8' })
  res.end(`Stats server. The docs pages connect to ws://${HOST}:${PORT}/stats.\n`)
})
const wss = new WebSocketServer({ server: http, path: '/stats' })
let stop = null
let last = null

wss.on('connection', (ws) => {
  if (last) ws.send(last)
  stop ??= startSampling((line) => {
    last = line
    for (const client of wss.clients) if (client.readyState === 1) client.send(line)
  })
  ws.on('close', () => {
    if (wss.clients.size === 0 && stop) { stop(); stop = null; last = null }
  })
})

http.listen(PORT, HOST, () => console.log(`Stats server on ws://${HOST}:${PORT}/stats (${process.platform}). Stop with Ctrl+C.`))
