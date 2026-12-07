import fs from 'fs';
import path from 'path';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Use frontend/.env if present; otherwise fall back to repository root .env
const localEnvPath = path.resolve(__dirname, '.env');
const envDir = fs.existsSync(localEnvPath) ? '.' : '..';

export default defineConfig({
  envDir,
  plugins: [react()],
  resolve: {
    preserveSymlinks: true,
  },
  server: {
    port: 5173,
    fs: {
      strict: false,
      allow: ['..', 'D:/', 'E:/'],
    },
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
  preview: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
});
