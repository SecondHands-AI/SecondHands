import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

// The Python service listens on SECONDHANDS_API_PORT (default 8765); the same variable
// points this proxy at it, so `SECONDHANDS_API_PORT=8800 just dev-ui` matches
// `SECONDHANDS_API_PORT=8800 just dev-api`.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, '.', 'SECONDHANDS_')
  const apiPort = Number(env.SECONDHANDS_API_PORT) || 8765
  // Extra host names the dev server answers to, e.g. the tailnet-only `tailscale serve` name.
  const allowedHosts = (env.SECONDHANDS_ALLOWED_HOSTS || '').split(',').map((h) => h.trim()).filter(Boolean)
  return {
    plugins: [react()],
    server: {
      host: '127.0.0.1', port: 5173, strictPort: true, allowedHosts,
      proxy: { '/api': { target: `http://127.0.0.1:${apiPort}`, ws: true } },
    },
  }
})
