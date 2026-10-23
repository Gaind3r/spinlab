import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// L'API FastAPI écoute sur 127.0.0.1:8765 (`make api`). En développement comme en `preview`,
// tout appel `/api/...` est relayé vers elle : le navigateur ne parle qu'à un seul hôte.
const proxy = { '/api': { target: 'http://127.0.0.1:8765', changeOrigin: false } }

export default defineConfig({
  plugins: [react()],
  server: { host: '127.0.0.1', port: 5173, strictPort: true, proxy },
  preview: { host: '127.0.0.1', port: 5173, strictPort: true, proxy },
  build: { outDir: 'dist', sourcemap: false, target: 'es2022' },
})
