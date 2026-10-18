import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1', port: 5173, strictPort: true,
    fs: { allow: ['..'] },
    proxy: { '/api': { target: `http://127.0.0.1:${process.env.SECONDHANDS_API_PORT || '8765'}`, ws: true } },
  },
  preview: {
    host: '127.0.0.1', port: 5173, strictPort: true,
    proxy: { '/api': { target: `http://127.0.0.1:${process.env.SECONDHANDS_API_PORT || '8765'}`, ws: true } },
  },
})
