/**
 * Forces every mocked endpoint into a chosen response state.
 *
 * Loading, empty, error and permission-denied states are otherwise almost
 * impossible to reach on demand — you would have to break the backend to see
 * them — which is exactly why they were the least-designed parts of the app.
 * The dev panel (Ctrl+Shift+D) writes here.
 */

export type DemoState = 'populated' | 'loading' | 'empty' | 'error' | 'denied';

const STORAGE_KEY = 'sc-demo-state';
const DELAY_KEY = 'sc-demo-delay';

let current: DemoState = readState();
let latencyMs = readDelay();

function readState(): DemoState {
  if (typeof window === 'undefined') return 'populated';
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    const allowed: DemoState[] = ['populated', 'loading', 'empty', 'error', 'denied'];
    return allowed.includes(raw as DemoState) ? (raw as DemoState) : 'populated';
  } catch {
    return 'populated';
  }
}

function readDelay(): number {
  if (typeof window === 'undefined') return 220;
  try {
    const raw = Number(window.localStorage.getItem(DELAY_KEY));
    return Number.isFinite(raw) && raw >= 0 ? raw : 220;
  } catch {
    return 220;
  }
}

export function getDemoState(): DemoState {
  return current;
}

export function setDemoState(next: DemoState): void {
  current = next;
  // Guarded for non-browser callers (the handler test harness runs under
  // msw/node, where `window` does not exist).
  if (typeof window === 'undefined') return;
  try {
    window.localStorage.setItem(STORAGE_KEY, next);
  } catch {
    // Storage unavailable — the in-memory value still applies for this session.
  }
  window.dispatchEvent(new CustomEvent('demo:state', { detail: next }));
}

export function getLatency(): number {
  return latencyMs;
}

export function setLatency(ms: number): void {
  latencyMs = Math.max(0, ms);
  if (typeof window === 'undefined') return;
  try {
    window.localStorage.setItem(DELAY_KEY, String(latencyMs));
  } catch {
    // Same as above — non-fatal.
  }
}
