import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { fileURLToPath, URL } from 'node:url'
import { existsSync, rmSync } from 'node:fs'

// Function form so `mode` is available — the production build differs from dev
// (see build.sourcemap below).
/**
 * MSW's worker script lives in `public/`, which Vite copies verbatim into
 * `dist/`. The mock *code* is correctly kept out of the bundle — main.tsx
 * imports it dynamically behind a VITE_DEMO_MODE check — but the worker file
 * itself was still being served from the production origin, where a script
 * capable of intercepting every fetch on the site has no business being.
 *
 * It stays in `public/` so `npm run dev` and demo builds work from a fresh
 * clone; it is dropped from the output whenever demo mode is off.
 */
function dropMockWorker(enabled: boolean) {
  return {
    name: 'drop-mock-worker',
    apply: 'build' as const,
    generateBundle(_options: unknown, bundle: Record<string, unknown>) {
      if (enabled) return
      delete bundle['mockServiceWorker.js']
    },
    closeBundle() {
      if (enabled) return
      const file = fileURLToPath(new URL('./dist/mockServiceWorker.js', import.meta.url))
      if (existsSync(file)) rmSync(file)
    },
  }
}

export default defineConfig(({ mode }) => ({
  plugins: [react(), dropMockWorker(mode !== 'production' || process.env.VITE_DEMO_MODE === '1')],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    host: '0.0.0.0',
    port: 5173,
    strictPort: true,
    allowedHosts: true,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/auth': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
  build: {
    // Source maps are for development only. Shipping them meant 124 .map files
    // — roughly half of the 16 MB served by nginx — and published the complete
    // original TypeScript source, including comments, to anyone who opened
    // devtools on the deployed site.
    //
    // 'hidden' would keep maps for an error reporter without the sourceMappingURL
    // comment; there is no error reporter wired up here, so they are simply off
    // in production builds and on everywhere else.
    sourcemap: mode !== 'production',
    chunkSizeWarningLimit: 1000,
  },
}))
