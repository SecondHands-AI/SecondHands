// Shows the CPU, memory, GPU and NPU utilization of the machine running the stats server
// (`just stats-server`, scripts/stats-server) as stats.js panels in a small floating window.
// Include both scripts at the end of a page, with paths relative to that page:
//
//   <script src="js/stats.min.js"></script>
//   <script src="js/hwstats.js"></script>
//
// An icon at the top left opens the window; its x shrinks it back to the icon. Drag the window
// anywhere to move it; - and + change the panel size. Open or closed, the size, and the position
// are remembered per site in localStorage. Without a server only the icon shows, and clicking it
// says how to start one. Pages served from this computer connect on load; pages from elsewhere,
// such as GitHub Pages, connect when the icon is clicked.
// Optional attributes: data-url, the WebSocket address, ws://127.0.0.1:8790/stats by default;
// data-scale, the starting size from 1 to 4, 2 by default (160 x 96 pixels per panel).
// Each sample is also dispatched as a "hwstats" event on window, with the sample in event.detail.
;(() => {
  const script = document.currentScript
  const url = script.dataset.url || 'ws://127.0.0.1:8790/stats'
  const local = ['localhost', '127.0.0.1', '[::1]', ''].includes(location.hostname)
  const NOT_CONNECTED = 'Stats server not connected. Run the just task: just stats-server\n\nFor the Snapdragon laptop, run it there and forward port 8790 over SSH.'
  const metrics = [
    ['cpu', 'CPU', '#0ff', '#002'],
    ['mem', 'MEM', '#0f0', '#020'],
    ['gpu', 'GPU', '#f08', '#201'],
    ['npu', 'NPU', '#fa0', '#210'],
  ]
  const STORE = 'hwstats'
  const MIN_SCALE = 1
  const MAX_SCALE = 4
  const saved = (() => { try { return JSON.parse(localStorage.getItem(STORE)) || {} } catch { return {} } })()
  let wanted = saved.open ?? false
  let open = false
  let scale = clamp(saved.scale ?? (Number(script.dataset.scale) || 2))
  let x = saved.x ?? 8
  let y = saved.y ?? 8
  let lastSample = null
  let socket = null
  let connected = false
  let retryDelay = 2000
  let panels = {}

  function clamp(value) { return Math.min(MAX_SCALE, Math.max(MIN_SCALE, Number(value) || 2)) }
  function save() { try { localStorage.setItem(STORE, JSON.stringify({ open: wanted, scale, x, y })) } catch {} }

  const css = document.createElement('style')
  css.textContent = `
    .hwstats-icon, .hwstats-window button { all: unset; box-sizing: border-box; display: grid; place-items: center; cursor: pointer; }
    .hwstats-icon { position: fixed; top: 0; left: 0; z-index: 10000; width: 32px; height: 32px; background: #111;
      border-bottom-right-radius: 6px; transition: opacity 0.2s; }
    .hwstats-icon:hover, .hwstats-window button:hover { background: #333; }
    .hwstats-icon:focus-visible, .hwstats-window button:focus-visible { outline: 2px solid #fa0; outline-offset: -2px; }
    .hwstats-window { position: fixed; z-index: 10001; background: #000; border: 1px solid #333; border-radius: 6px;
      overflow: hidden; box-shadow: 0 6px 24px rgba(0, 0, 0, 0.35); transform-origin: 0 0;
      cursor: move; user-select: none; touch-action: none;
      transition: transform 0.22s ease, opacity 0.22s ease, visibility 0.22s; }
    .hwstats-bar { display: flex; align-items: center; gap: 6px; height: 28px; padding: 0 2px 0 10px; background: #111;
      color: #ddd; font: 600 13px/1 system-ui, sans-serif; }
    .hwstats-dot { width: 8px; height: 8px; border-radius: 50%; background: #c44; }
    .hwstats-dot.on { background: #2c6; }
    .hwstats-bar span { flex: 1; }
    .hwstats-window button { min-width: 26px; height: 24px; padding: 0 4px; border-radius: 4px; color: #ddd;
      font: 600 18px/1 system-ui, sans-serif; cursor: pointer; }
    .hwstats-window button:disabled { opacity: 0.35; cursor: default; background: none; }
    .hwstats-panels { display: flex; gap: 2px; padding: 2px; transition: opacity 0.25s; }
    .hwstats-panels.off { opacity: 0.35; }`
  document.head.appendChild(css)

  const icon = document.createElement('button')
  icon.type = 'button'
  icon.className = 'hwstats-icon'
  icon.title = 'Show stats'
  icon.setAttribute('aria-label', 'Show stats')
  icon.innerHTML = '<svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true"><rect x="2" y="9" width="3" height="7" fill="#0ff"/><rect x="7.5" y="4" width="3" height="12" fill="#0f0"/><rect x="13" y="7" width="3" height="9" fill="#fa0"/></svg>'
  icon.addEventListener('click', async () => {
    if (connected || await connect()) setOpen(true)
    else alert(NOT_CONNECTED)
  })

  const win = document.createElement('div')
  win.className = 'hwstats-window'
  win.setAttribute('role', 'dialog')
  win.setAttribute('aria-label', 'Stats')
  const bar = document.createElement('div')
  bar.className = 'hwstats-bar'
  const dot = document.createElement('i')
  dot.className = 'hwstats-dot'
  const title = document.createElement('span')
  title.textContent = 'Stats'
  const smaller = button('\u2212', 'Smaller panels', () => resize(scale - 0.5))
  const bigger = button('+', 'Larger panels', () => resize(scale + 0.5))
  const close = button('\u00d7', 'Close stats', () => setOpen(false))
  bar.append(dot, title, smaller, bigger, close)
  const panelRow = document.createElement('div')
  panelRow.className = 'hwstats-panels off'
  win.append(bar, panelRow)

  function button(text, label, onClick) {
    const b = document.createElement('button')
    b.type = 'button'
    b.textContent = text
    b.title = label
    b.setAttribute('aria-label', label)
    b.addEventListener('click', onClick)
    return b
  }

  function resize(next) {
    scale = clamp(next)
    save()
    build()
  }

  // Stats.Panel sizes its canvas and font from window.devicePixelRatio, so a larger ratio while
  // creating the panels gives sharp large panels; the page's own ratio is restored afterwards.
  function withPixelRatio(ratio, create) {
    const own = Object.getOwnPropertyDescriptor(window, 'devicePixelRatio')
    try { Object.defineProperty(window, 'devicePixelRatio', { value: ratio, configurable: true }) } catch { return create() }
    try { return create() } finally {
      if (own) Object.defineProperty(window, 'devicePixelRatio', own)
      else delete window.devicePixelRatio
    }
  }

  function build() {
    panelRow.replaceChildren()
    panels = {}
    for (const [key, name, fg, bg] of metrics) {
      const panel = withPixelRatio((window.devicePixelRatio || 1) * scale, () => new Stats.Panel(name, fg, bg))
      panel.dom.style.width = `${80 * scale}px`
      panel.dom.style.height = `${48 * scale}px`
      panels[key] = { panel, name, fg, bg }
      panelRow.appendChild(panel.dom)
    }
    smaller.disabled = scale <= MIN_SCALE
    bigger.disabled = scale >= MAX_SCALE
    if (lastSample) show(lastSample)
    keepOnScreen()
  }

  function keepOnScreen() {
    x = Math.max(0, Math.min(x, innerWidth - win.offsetWidth))
    y = Math.max(0, Math.min(y, innerHeight - win.offsetHeight))
    win.style.left = `${x}px`
    win.style.top = `${y}px`
  }

  // Closed, the window shrinks into the icon at the top left; open, it grows back to its place.
  function setOpen(next, remember = true) {
    open = next
    if (remember) { wanted = next; save() }
    win.style.transform = open ? 'none' : `translate(${-x}px, ${-y}px) scale(0.05)`
    win.style.opacity = open ? '1' : '0'
    win.style.visibility = open ? 'visible' : 'hidden'
    icon.style.opacity = open ? '0' : '1'
    icon.style.visibility = open ? 'hidden' : 'visible'
    if (open) keepOnScreen()
  }

  // Drag the window from anywhere except its buttons.
  win.addEventListener('pointerdown', (event) => {
    if (event.button !== 0 || event.target.closest('button')) return
    event.preventDefault()
    const dx = event.clientX - x
    const dy = event.clientY - y
    win.setPointerCapture(event.pointerId)
    win.style.transition = 'none'
    const move = (e) => { x = e.clientX - dx; y = e.clientY - dy; keepOnScreen() }
    const up = () => {
      win.removeEventListener('pointermove', move)
      win.removeEventListener('pointerup', up)
      win.removeEventListener('pointercancel', up)
      win.style.transition = ''
      save()
    }
    win.addEventListener('pointermove', move)
    win.addEventListener('pointerup', up)
    win.addEventListener('pointercancel', up)
  })
  addEventListener('resize', () => { if (open) keepOnScreen() })

  // Stats.Panel labels a value as "12 CPU (0-30)"; redraw the label row as "CPU 12%", or "NPU n/a"
  // when the server has no value for it.
  function draw({ panel, name, fg, bg }, value) {
    if (value != null) panel.update(value, 100)
    const canvas = panel.dom
    const context = canvas.getContext('2d')
    const pr = canvas.width / 80
    context.globalAlpha = 1
    context.fillStyle = bg
    context.fillRect(0, 0, canvas.width, 15 * pr)
    context.fillStyle = fg
    context.fillText(value == null ? `${name} n/a` : `${name} ${Math.round(value)}%`, 3 * pr, 2 * pr)
  }

  function show(sample) {
    for (const key in panels) draw(panels[key], sample[key])
  }

  // Resolves true once connected, false if the server is not there. After a connection drops it
  // retries with a growing delay; a server that was never reached is only tried again on a click.
  function connect() {
    if (socket) return new Promise((resolve) => setTimeout(() => resolve(connected), 1500))
    return new Promise((resolve) => {
      const ws = new WebSocket(url)
      socket = ws
      ws.onopen = () => {
        connected = true
        retryDelay = 2000
        panelRow.classList.remove('off')
        dot.classList.add('on')
        bar.title = `Connected to ${url}`
        if (wanted && !open) setOpen(true, false)
        resolve(true)
      }
      ws.onmessage = (event) => {
        lastSample = JSON.parse(event.data)
        show(lastSample)
        window.dispatchEvent(new CustomEvent('hwstats', { detail: lastSample }))
      }
      ws.onclose = () => {
        const wasConnected = connected
        socket = null
        connected = false
        panelRow.classList.add('off')
        dot.classList.remove('on')
        bar.title = `Disconnected from ${url}`
        resolve(false)
        if (wasConnected) {
          setTimeout(() => { if (!socket) connect() }, retryDelay)
          retryDelay = Math.min(retryDelay * 2, 30000)
        }
      }
    })
  }

  function mount() {
    win.style.transition = 'none'
    icon.style.transition = 'none'
    document.body.append(icon, win)
    build()
    // Until the server answers, only the icon shows; a remembered open window reopens on connect.
    setOpen(false, false)
    // Animate only after the first placement, so a closed window does not shrink on page load.
    requestAnimationFrame(() => requestAnimationFrame(() => { win.style.transition = ''; icon.style.transition = '' }))
  }
  if (document.body) mount()
  else document.addEventListener('DOMContentLoaded', mount)
  if (local) connect()
})()
