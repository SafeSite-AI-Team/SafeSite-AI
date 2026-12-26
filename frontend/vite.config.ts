/// <reference types="vitest/config" />
import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';

const nodeGlobals = globalThis as unknown as {
  process?: { cwd: () => string; env: Record<string, string | undefined> };
  console?: { warn: (message: string) => void };
};

export default defineConfig(({ command, mode }) => {
  const cwd = nodeGlobals.process?.cwd() ?? '.';
  const nodeEnv = nodeGlobals.process?.env ?? {};
  const env = loadEnv(mode, cwd, 'VITE_');
  const apiUrl = (env.VITE_API_BASE_URL || nodeEnv.VITE_API_BASE_URL || '').trim();

  if (command === 'build') {
    if (nodeEnv.VERCEL === '1') {
      if (!apiUrl) {
        throw new Error(
          'VITE_API_BASE_URL must be configured in Vercel Project Environment Variables.',
        );
      }
      if (!apiUrl.startsWith('https://')) {
        throw new Error('VITE_API_BASE_URL must use HTTPS on Vercel to avoid Mixed Content.');
      }
      if (/^https?:\/\/(localhost|127\.0\.0\.1)(:|\/|$)/i.test(apiUrl)) {
        throw new Error('VITE_API_BASE_URL must not point to localhost or 127.0.0.1 on Vercel.');
      }
    } else if (!apiUrl) {
      nodeGlobals.console?.warn(
        '[SafeSite AI] VITE_API_BASE_URL is unset; falling back to http://127.0.0.1:8000/api/v1.',
      );
    }
  }

  return {
    plugins: [react()],
    server: {
      host: '127.0.0.1',
      port: 5173,
      strictPort: false,
    },
    preview: {
      host: '127.0.0.1',
      port: 4173,
    },
    build: {
      rollupOptions: {
        output: {
          manualChunks: {
            'vendor-react': ['react', 'react-dom', 'react-router-dom'],
            'vendor-charts': ['recharts'],
            'vendor-icons': ['lucide-react'],
            'vendor-http': ['axios'],
          },
        },
      },
    },
    test: {
      globals: true,
      environment: 'jsdom',
      setupFiles: ['./src/tests/setup.ts'],
      exclude: ['**/node_modules/**', '**/dist/**', 'e2e/**'],
      css: false,
    },
  };
});
