import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  // Dev: same-origin /api so cookies and CSRF behave as in production (nginx proxies /api).
  server: { proxy: { '/api': process.env.API_URL ?? 'http://127.0.0.1:18400' } },
})
