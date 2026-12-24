import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// In development Vite plays the role nginx has in production: same-origin /api.
const api = process.env.API_PROXY_TARGET ?? 'http://localhost:8000'

export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { '/api': api, '/ready': api, '/health': api } },
  build: { chunkSizeWarningLimit: 900 },
  test: { environment: 'jsdom', include: ['src/**/*.test.{ts,tsx}'] },
})
