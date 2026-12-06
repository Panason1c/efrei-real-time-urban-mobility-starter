import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// En dev, /api est relayé vers l'API FastAPI (docker compose : localhost:8000).
// En production, nginx fait le même relais (voir nginx.conf.template).
export default defineConfig({
  plugins: [react()],
  build: { chunkSizeWarningLimit: 1000 },
  server: {
    port: 5173,
    proxy: {
      '/api': process.env.VITE_API_PROXY ?? 'http://localhost:8000',
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/setupTests.js'],
    coverage: {
      provider: 'v8',
      reporter: ['text', 'lcov'],
      include: ['src/**/*.{js,jsx}'],
      // main.jsx : simple montage React dans le DOM ; setupTests : configuration des tests
      exclude: ['src/main.jsx', 'src/setupTests.js', 'src/testData.js', 'src/**/*.test.{js,jsx}'],
      // Seuil bloquant : la CI échoue sous 80 %
      thresholds: { lines: 80, statements: 80, functions: 80, branches: 80 },
    },
  },
})
