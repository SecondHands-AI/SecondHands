/**
 * The analysis engine in a Web Worker: CPython (Pyodide, WebAssembly) running the laptop's
 * own `secondhands` package through `secondhands.browser.service.BrowserService`.
 *
 * The page sends `{id, op, args}` with `op` one of `init`, `command`, `frame`, `request`;
 * every reply is `{id, ok, value}` or `{id, ok: false, error}`, and loading progress is
 * posted as `{status}`. Arguments and results cross as JSON text, which avoids Pyodide
 * proxy lifetimes. The database and keypoint traces live in `/data`, an IndexedDB-backed
 * folder (IDBFS) synced after every change, so sessions survive a reload on this device.
 */

export const PYODIDE_VERSION = '0.27.7'
const PYODIDE_URL = `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/`

interface Pyodide {
  loadPackage: (names: string[]) => Promise<void>
  unpackArchive: (buffer: ArrayBuffer, format: string, options?: { extractDir?: string }) => void
  runPython: (code: string) => unknown
  globals: { get: (name: string) => (...args: string[]) => string }
  FS: {
    mkdirTree: (path: string) => void
    mount: (type: unknown, options: object, path: string) => void
    syncfs: (populate: boolean, callback: (error: unknown) => void) => void
    filesystems: { IDBFS: unknown }
  }
}

type Request = { id: number; op: 'init'; args: { engineUrl: string } }
  | { id: number; op: 'command'; args: { message: object; context?: object } }
  | { id: number; op: 'frame'; args: { landmarks: number[][] | null; capturedMs: number; imageSize: [number, number]; inferenceMs: number } }
  | { id: number; op: 'request'; args: { method: string; path: string; query: Record<string, string>; body: unknown } }

let pyodide: Pyodide | null = null
let call: ((op: string, payload: string) => string) | null = null
let ready: Promise<void> | null = null

const status = (text: string) => postMessage({ status: text })

function sync(populate: boolean): Promise<void> {
  return new Promise(resolve => pyodide!.FS.syncfs(populate, () => resolve()))
}

// Writes are batched: one IndexedDB sync at most every half second, plus one at the end.
let syncTimer: ReturnType<typeof setTimeout> | null = null
function scheduleSync() {
  if (syncTimer) return
  syncTimer = setTimeout(() => { syncTimer = null; void sync(false) }, 500)
}

async function init(engineUrl: string) {
  status('Loading the analysis engine (Python in your browser, first time about 15 MB)…')
  const { loadPyodide } = await import(/* @vite-ignore */ `${PYODIDE_URL}pyodide.mjs`) as { loadPyodide: (options: object) => Promise<Pyodide> }
  pyodide = await loadPyodide({ indexURL: PYODIDE_URL })
  const [archive] = await Promise.all([
    fetch(engineUrl).then(response => {
      if (!response.ok) throw new Error(`engine archive ${response.status}`)
      return response.arrayBuffer()
    }),
    pyodide.loadPackage(['numpy', 'sqlite3']),
  ])
  pyodide.unpackArchive(archive, 'zip', { extractDir: '/engine' })
  pyodide.FS.mkdirTree('/data')
  pyodide.FS.mount(pyodide.FS.filesystems.IDBFS, {}, '/data')
  await sync(true)
  pyodide.runPython(`
import json, sys
sys.path.insert(0, "/engine")
from secondhands.browser.service import BrowserService
_service = BrowserService("/data", classifier_weights="/engine/models/phase_mlp/phase_mlp_weights.npz")

def _call(op, payload):
    args = json.loads(payload)
    if op == "command":
        value = _service.command(args["message"], args.get("context"))
    elif op == "frame":
        value = _service.frame(args["landmarks"], args["capturedMs"], args["imageSize"], args["inferenceMs"])
    else:
        value = _service.request(args["method"], args["path"], args.get("query") or {}, args.get("body"))
    return json.dumps(value)
`)
  call = pyodide.globals.get('_call')
  status('')
}

self.onmessage = async (event: MessageEvent<Request>) => {
  const { id, op, args } = event.data
  try {
    if (op === 'init') {
      ready ??= init(args.engineUrl)
      ready.catch(() => { ready = null })
      await ready
      postMessage({ id, ok: true, value: null })
      return
    }
    if (!ready) throw new Error('Engine not loaded')
    await ready
    const value = JSON.parse(call!(op, JSON.stringify(args)))
    postMessage({ id, ok: true, value })
    const mutates = op === 'command' ? (args as { message: { type?: string } }).message.type !== 'ping'
      : op === 'request' && (args as { method: string }).method !== 'GET'
    if (mutates) scheduleSync()
  } catch (error) {
    status('')
    postMessage({ id, ok: false, error: error instanceof Error ? error.message : String(error) })
  }
}
