import { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { getDemoState, setDemoState, getLatency, setLatency, type DemoState } from './state';

/**
 * Dev-only control panel — Ctrl+Shift+D.
 *
 * Loading, empty, error and permission-denied are the four states you can
 * normally only reach by breaking the backend, which is why they were the
 * least-designed parts of the app. This makes each one a keystroke away so
 * they can be designed and QA'd like any other screen.
 *
 * Rendered only when VITE_DEMO_MODE=1, and tree-shaken out of production.
 */

const STATES: Array<{ id: DemoState; label: string; hint: string }> = [
  { id: 'populated', label: 'Populated', hint: 'Seeded fixtures' },
  { id: 'loading', label: 'Loading', hint: 'Never resolves' },
  { id: 'empty', label: 'Empty', hint: 'No rows' },
  { id: 'error', label: 'Error', hint: 'HTTP 503' },
  { id: 'denied', label: 'Denied', hint: 'HTTP 403' },
];

const LATENCIES = [0, 220, 800, 2500];

export function DemoPanel(): JSX.Element | null {
  const [open, setOpen] = useState(false);
  const [state, setState] = useState<DemoState>(getDemoState);
  const [latency, setLatencyValue] = useState(getLatency);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.ctrlKey && event.shiftKey && event.key.toLowerCase() === 'd') {
        event.preventDefault();
        setOpen((previous) => !previous);
      }
      if (event.key === 'Escape') setOpen(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  if (typeof document === 'undefined') return null;

  const applyState = (next: DemoState) => {
    setDemoState(next);
    setState(next);
    // React Query caches the previous state's response, so a reload is the
    // honest way to show what a cold visit to each state looks like.
    window.location.reload();
  };

  const applyLatency = (ms: number) => {
    setLatency(ms);
    setLatencyValue(ms);
  };

  return createPortal(
    <>
      {!open && (
        <button
          type="button"
          onClick={() => setOpen(true)}
          title="Demo controls (Ctrl+Shift+D)"
          className="fixed bottom-4 right-4 z-[9999] rounded-pill border border-accent-line bg-surface px-3 py-1.5 font-data text-2xs font-semibold text-accent shadow-e3"
        >
          demo: {state}
        </button>
      )}

      {open && (
        <div
          role="dialog"
          aria-label="Demo controls"
          className="fixed bottom-4 right-4 z-[9999] w-[280px] rounded-card border border-line bg-surface p-s4 shadow-e4"
        >
          <div className="flex items-baseline justify-between">
            <p className="eyebrow">Demo controls</p>
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="font-data text-2xs text-content-3 hover:text-content"
            >
              esc
            </button>
          </div>

          <p className="mt-s3 font-data text-2xs uppercase tracking-wide text-content-3">
            Response state
          </p>
          <div className="mt-s2 grid gap-s1">
            {STATES.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => applyState(item.id)}
                aria-pressed={state === item.id}
                className={[
                  'flex items-baseline justify-between rounded-control border px-s3 py-s2 text-left text-xs transition-colors duration-micro',
                  state === item.id
                    ? 'border-accent-line bg-accent-soft text-accent'
                    : 'border-line bg-surface-2 text-content-2 hover:border-line-strong',
                ].join(' ')}
              >
                <span className="font-semibold">{item.label}</span>
                <span className="font-data text-2xs text-content-3">{item.hint}</span>
              </button>
            ))}
          </div>

          <p className="mt-s4 font-data text-2xs uppercase tracking-wide text-content-3">
            Latency
          </p>
          <div className="mt-s2 flex gap-s1">
            {LATENCIES.map((ms) => (
              <button
                key={ms}
                type="button"
                onClick={() => applyLatency(ms)}
                aria-pressed={latency === ms}
                className={[
                  'flex-1 rounded-control border px-s2 py-s1 font-data text-2xs transition-colors duration-micro',
                  latency === ms
                    ? 'border-accent-line bg-accent-soft text-accent'
                    : 'border-line bg-surface-2 text-content-2 hover:border-line-strong',
                ].join(' ')}
              >
                {ms}ms
              </button>
            ))}
          </div>

          <p className="mt-s3 text-2xs leading-snug text-content-3">
            Changing state reloads the page so caches do not mask it.
          </p>
        </div>
      )}
    </>,
    document.body
  );
}
