import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

const port = Number(process.env.HALLUCHECK_UI_PORT ?? 5173)

export default defineConfig({
  plugins: [react()],
  // Local only, and never silently on another port: the API allows one origin.
  server: { host: '127.0.0.1', port, strictPort: true },
  preview: { host: '127.0.0.1', port, strictPort: true },
  define: {
    __API_URL__: JSON.stringify(`http://127.0.0.1:${process.env.HALLUCHECK_API_PORT ?? 8000}`),
  },
})
