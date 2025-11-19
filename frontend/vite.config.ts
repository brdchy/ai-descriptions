import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Получаем адрес бэкенда из переменной окружения или используем localhost
const BACKEND_URL = process.env.VITE_BACKEND_URL || 'http://localhost:8001'

export default defineConfig({
  plugins: [react()],
  server: {
    host: '0.0.0.0', // Доступ из локальной сети
    port: 5173,
    proxy: {
      '/api': {
        target: BACKEND_URL,
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, '')
      }
    }
  }
})


