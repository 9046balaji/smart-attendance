import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App.tsx'
import './index.css'
import {
  applyTheme,
  applyDensity,
  resolveInitialTheme,
  resolveInitialDensity,
} from '@/utils/theme'

// Applied before React mounts. Doing this in an effect inside AppLayout meant
// the first paint always used the default theme, so a light-mode user saw a
// dark flash on every reload.
applyTheme(resolveInitialTheme())
applyDensity(resolveInitialDensity())

/**
 * Demo mode serves the whole app from seeded in-browser fixtures. It is the
 * only way to see populated screens without a live backend, and it is
 * dev/preview only — the import is dynamic so MSW never enters a production
 * bundle.
 */
async function enableDemoMode(): Promise<void> {
  if (!import.meta.env.DEV && import.meta.env.VITE_DEMO_MODE !== '1') return
  if (import.meta.env.VITE_DEMO_MODE !== '1') return

  const { startMockWorker } = await import('@/mocks/browser')
  await startMockWorker()
}

enableDemoMode()
  .catch((error) => {
    console.error('[demo] failed to start mock worker; falling back to the live API', error)
  })
  .finally(() => {
    ReactDOM.createRoot(document.getElementById('root')!).render(
      <React.StrictMode>
        <App />
      </React.StrictMode>,
    )
  })
