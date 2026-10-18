/** File names and browser downloads for camera-mode results. Nothing is uploaded. */

const pad = (n: number) => String(n).padStart(2, '0')

/** `5xsts_P-B_20261018-142501`: protocol, role label and local start time. */
export function fileStem(protocol: string, label: string, at: Date): string {
  const safeLabel = label.trim().replace(/[^A-Za-z0-9-]+/g, '-').replace(/^-+|-+$/g, '') || 'unlabelled'
  const stamp = `${at.getFullYear()}${pad(at.getMonth() + 1)}${pad(at.getDate())}-${pad(at.getHours())}${pad(at.getMinutes())}${pad(at.getSeconds())}`
  return `${protocol}_${safeLabel}_${stamp}`
}

/** Save text as a file through a temporary object URL and anchor. */
export function downloadText(name: string, text: string, type: string): void {
  const url = URL.createObjectURL(new Blob([text], { type }))
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = name
  anchor.rel = 'noopener'
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}
