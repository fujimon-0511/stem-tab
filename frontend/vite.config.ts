/// <reference types="vitest" />
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    // 開発中は /api をバックエンド（FastAPI）へ転送する
    proxy: { '/api': 'http://localhost:8000' },
  },
  test: { environment: 'node' },
})
