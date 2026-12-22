import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 开发期三服务并存：Vue(5173) → /api 转发到 Java(18080)、/agent 转发到 Python(8000)
export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    open: false,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:18080',
        changeOrigin: true
      },
      '/agent': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
        rewrite: (p) => p.replace(/^\/agent/, '')
      }
    }
  },
  build: {
    outDir: 'dist',
    chunkSizeWarningLimit: 900
  }
})
