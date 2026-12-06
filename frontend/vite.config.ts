/// <reference types="vitest/config" />
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// relative base works on any github pages subpath; override with VITE_BASE=/repo-name/
export default defineConfig({
  base: process.env.VITE_BASE ?? './',
  plugins: [react()],
  build: { rollupOptions: { output: { manualChunks: { recharts: ['recharts'] } } } },
  server: { port: 5173, strictPort: true },
  test: { environment: 'node', include: ['src/**/*.test.{ts,tsx}'] },
})
