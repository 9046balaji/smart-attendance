export type ThemeMode = 'dark' | 'light';
export type Density = 'comfortable' | 'compact';

export const THEME_STORAGE_KEY = 'ui-storage';
export const DENSITY_STORAGE_KEY = 'sc-density';

/**
 * Single place that mutates the document for theming.
 *
 * Two systems have to agree:
 *   - Tailwind `dark:` variants (used across ~50 unmigrated pages) read the
 *     `.dark` class.
 *   - styles/tokens.css reads `[data-theme]`.
 *
 * Setting only one leaves the app rendering one theme's text on the other
 * theme's ground, so both are always written here together.
 */
export function applyTheme(theme: ThemeMode): void {
  if (typeof document === 'undefined') return;

  const root = document.documentElement;
  root.classList.toggle('dark', theme === 'dark');
  root.classList.toggle('light', theme === 'light');
  root.dataset.theme = theme;
  root.style.colorScheme = theme;
}

export function applyDensity(density: Density): void {
  if (typeof document === 'undefined') return;
  document.documentElement.dataset.density = density;
}

/**
 * Reads the persisted theme without pulling in the zustand store, so it can run
 * before React mounts. Falls back to the OS preference rather than assuming
 * dark — a user on a light OS should not get a dark flash.
 */
export function resolveInitialTheme(): ThemeMode {
  if (typeof window === 'undefined') return 'dark';

  try {
    const raw = window.localStorage.getItem(THEME_STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as { state?: { theme?: ThemeMode } };
      const stored = parsed?.state?.theme;
      if (stored === 'dark' || stored === 'light') return stored;
    }
  } catch {
    // Corrupt or unavailable storage (private mode, blocked site data) — fall
    // through to the OS preference.
  }

  return window.matchMedia?.('(prefers-color-scheme: light)').matches ? 'light' : 'dark';
}

export function resolveInitialDensity(): Density {
  if (typeof window === 'undefined') return 'comfortable';
  try {
    return window.localStorage.getItem(DENSITY_STORAGE_KEY) === 'compact'
      ? 'compact'
      : 'comfortable';
  } catch {
    return 'comfortable';
  }
}
