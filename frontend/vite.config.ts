import { fileURLToPath, URL } from 'node:url';
import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';

// In dev, /api/* is proxied to the API gateway (docker compose), so the app
// always talks to the backend the same way it does in production.
const gatewayUrl = process.env.VITE_GATEWAY_URL ?? 'http://localhost:8080';
const marketDataUrl = process.env.VITE_MARKETDATA_URL ?? 'http://localhost:8000';

// VITE_LOCAL_BACKEND=1: skip the gateway and proxy each /api/<service> straight
// to the ports scripts/run-backend.sh uses, stripping the prefix like the gateway does.
const localPorts = {
  market: 8001,
  strategy: 8002,
  trading: 8003,
  portfolio: 8004,
  notification: 8005,
};
const localProxy = Object.fromEntries(
  Object.entries(localPorts).map(([service, port]) => [
    `/api/${service}`,
    {
      target: `http://localhost:${port}`,
      changeOrigin: true,
      rewrite: (path: string) => path.replace(new RegExp(`^/api/${service}`), ''),
    },
  ]),
);
const defaultProxy = {
  '/api/market': {
    target: marketDataUrl,
    changeOrigin: true,
    rewrite: (path: string) => path.replace(/^\/api\/market/, ''),
  },
  '/api': { target: gatewayUrl, changeOrigin: true },
};

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  server: {
    port: 5173,
    proxy: process.env.VITE_LOCAL_BACKEND === '1' ? localProxy : defaultProxy,
  },
  test: {
    globals: true,
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    include: ['src/**/*.test.{ts,tsx}'],
    coverage: {
      provider: 'v8',
      reporter: ['text', 'lcov', 'cobertura'],
      include: ['src/**/*.{ts,tsx}'],
      exclude: ['src/main.tsx', 'src/test/**', 'src/**/*.test.{ts,tsx}', 'src/vite-env.d.ts'],
      thresholds: { lines: 70 },
    },
  },
});
