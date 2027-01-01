import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  base: '/',
  server: {
    port: 5173,
    strictPort: true,
    // Same address for the page and the API, so the session cookie just works.
    proxy: { '/api': process.env.API_URL || 'http://127.0.0.1:8000' },
  },
})
