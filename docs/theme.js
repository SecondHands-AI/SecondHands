/* Site-wide theme for the MotionVitals Pages site: system, light or dark.
   The choice is stored in this browser and applied as data-theme on <html>, which every
   page's colour tokens follow. A small switch sits in the bottom-right corner unless the
   page sets data-no-theme-toggle on <html>. */
(function () {
  var KEY = 'mv-theme'
  var root = document.documentElement
  function get() { try { return localStorage.getItem(KEY) || 'system' } catch (e) { return 'system' } }
  function apply(theme) {
    if (theme === 'light' || theme === 'dark') root.setAttribute('data-theme', theme)
    else root.removeAttribute('data-theme')
  }
  apply(get())
  var buttons = []
  function render() {
    var current = get()
    buttons.forEach(function (b) { b.setAttribute('aria-pressed', String(b.dataset.theme === current)) })
  }
  function set(theme) { try { localStorage.setItem(KEY, theme) } catch (e) {} apply(theme); render() }
  window.mvTheme = { get: get, set: set }
  window.addEventListener('storage', function (e) { if (e.key === KEY) { apply(get()); render() } })
  function build() {
    if (root.hasAttribute('data-no-theme-toggle')) return
    var style = document.createElement('style')
    style.textContent = '#mv-theme{position:fixed;right:max(14px,env(safe-area-inset-right));bottom:max(14px,env(safe-area-inset-bottom));z-index:50;display:flex;gap:2px;padding:4px;border-radius:999px;background:rgba(20,34,30,.78);backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px);box-shadow:0 6px 24px rgba(0,0,0,.18);font:600 12px/1 "DM Sans","IBM Plex Sans",system-ui,sans-serif}' +
      '#mv-theme button{border:0;background:transparent;color:#e7efe9;padding:8px 11px;border-radius:999px;cursor:pointer;font:inherit;display:flex;align-items:center;gap:6px}' +
      '#mv-theme button[aria-pressed=true]{background:#f6f1e7;color:#1f3d36}' +
      '#mv-theme svg{width:14px;height:14px}'
    document.head.appendChild(style)
    var bar = document.createElement('div')
    bar.id = 'mv-theme'
    bar.setAttribute('role', 'group')
    bar.setAttribute('aria-label', 'Colour theme')
    var icons = {
      system: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/></svg>',
      light: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>',
      dark: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>'
    }
    ;['system', 'light', 'dark'].forEach(function (theme) {
      var b = document.createElement('button')
      b.type = 'button'
      b.dataset.theme = theme
      b.title = theme.charAt(0).toUpperCase() + theme.slice(1) + ' theme'
      b.innerHTML = icons[theme] + '<span>' + theme.charAt(0).toUpperCase() + theme.slice(1) + '</span>'
      b.addEventListener('click', function () { set(theme) })
      buttons.push(b)
      bar.appendChild(b)
    })
    document.body.appendChild(bar)
    render()
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', build)
  else build()
})()
