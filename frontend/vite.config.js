import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

const BACKEND_URL = 'http://127.0.0.1:8000';

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': { target: BACKEND_URL, changeOrigin: true },
      '/auth': { target: BACKEND_URL, changeOrigin: true },
      '/questions': { target: BACKEND_URL, changeOrigin: true },
      '/health': { target: BACKEND_URL, changeOrigin: true },
      '/concepts': { target: BACKEND_URL, changeOrigin: true },
      '/sessions': { target: BACKEND_URL, changeOrigin: true },
      '/evaluate': { target: BACKEND_URL, changeOrigin: true },
    },
  },
});
