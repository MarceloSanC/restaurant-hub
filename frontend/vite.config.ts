import { defineConfig } from 'vite'
import { fileURLToPath, URL } from 'node:url'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    port: 5173,
    // Escuta em todas as interfaces (IPv4 + IPv6 + rede local): sem isto o Vite
    // resolve `localhost` só para ::1 e o celular na rede não abre a SPA.
    host: true,
  },
})
