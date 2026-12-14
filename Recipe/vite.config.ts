import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(({ mode }) => ({
  plugins: [react()],
  root: 'frontend',
  base: '/',
  build: {
    // Keep the public Worker artifact away from FastAPI's local artifact.
    // Serving a public build locally would otherwise make it look for static
    // snapshots rather than the local /api routes.
    outDir: mode === 'public' ? '../static/worker' : '../static/dist',
    emptyOutDir: true,
  },
  server: {
    port: 5173,
    proxy: {
      '/api': 'http://127.0.0.1:8765',
    },
  },
}));
