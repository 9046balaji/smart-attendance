/**
 * T3.10 — one Recharts theme.
 *
 * The eight chart components each defined their own colours, grid styling and
 * tooltip. That is why no two charts in the app look like they belong to the
 * same product.
 *
 * Values resolve from CSS variables at call time rather than being captured at
 * module load, so charts follow a theme toggle without a remount.
 */

function cssVar(name: string, fallback: string): string {
  if (typeof window === 'undefined') return fallback;
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return value || fallback;
}

/**
 * Categorical series colours, ordered for maximum separation at the first four
 * — which is all most charts use. Never index past 6; beyond that a chart needs
 * a different encoding, not more hues.
 */
export function vizSeries(): string[] {
  return [
    cssVar('--sc-viz-1', '#4F46D6'),
    cssVar('--sc-viz-2', '#0E9CC9'),
    cssVar('--sc-viz-3', '#10794F'),
    cssVar('--sc-viz-4', '#9A6208'),
    cssVar('--sc-viz-5', '#B5387E'),
    cssVar('--sc-viz-6', '#5B6478'),
  ];
}

export function seriesColor(index: number): string {
  const palette = vizSeries();
  return palette[index % palette.length];
}

/** Semantic colours — for present/absent, pass/fail. Not categorical. */
export function semanticColor(tone: 'ok' | 'attention' | 'critical' | 'neutral' | 'info'): string {
  const map = {
    ok: ['--sc-ok', '#10794F'],
    attention: ['--sc-attention', '#9A6208'],
    critical: ['--sc-critical', '#C0322B'],
    neutral: ['--sc-neutral', '#6B7688'],
    info: ['--sc-info', '#0B6E9B'],
  } as const;
  const [name, fallback] = map[tone];
  return cssVar(name, fallback);
}

/** Spread onto `<CartesianGrid />`. Faint, horizontal only. */
export function gridProps() {
  return {
    stroke: cssVar('--sc-viz-grid', 'rgba(19,26,42,0.08)'),
    strokeDasharray: '0',
    vertical: false,
  } as const;
}

/** Spread onto `<XAxis />` / `<YAxis />`. */
export function axisProps() {
  const axis = cssVar('--sc-viz-axis', '#74809A');
  return {
    stroke: 'transparent',
    tick: {
      fill: axis,
      fontSize: 11,
      fontFamily: cssVar('--sc-font-data', 'monospace'),
    },
    tickLine: false,
    axisLine: false,
  } as const;
}

/** Spread onto `<Tooltip />`. */
export function tooltipProps() {
  return {
    cursor: { fill: cssVar('--sc-accent-soft', 'rgba(79,70,214,0.10)') },
    contentStyle: {
      background: cssVar('--sc-surface', '#ffffff'),
      border: `1px solid ${cssVar('--sc-line', '#D3DAE7')}`,
      borderRadius: cssVar('--sc-radius-control', '8px'),
      boxShadow: cssVar('--sc-e3', '0 12px 28px rgba(19,26,42,0.10)'),
      fontFamily: cssVar('--sc-font-body', 'sans-serif'),
      fontSize: 13,
      color: cssVar('--sc-text', '#131A2A'),
      padding: '8px 12px',
    },
    labelStyle: {
      color: cssVar('--sc-text-3', '#74809A'),
      fontFamily: cssVar('--sc-font-data', 'monospace'),
      fontSize: 11,
      marginBottom: 4,
    },
    itemStyle: { padding: 0 },
  } as const;
}

export function legendProps() {
  return {
    wrapperStyle: {
      fontFamily: cssVar('--sc-font-data', 'monospace'),
      fontSize: 11,
      color: cssVar('--sc-text-3', '#74809A'),
      paddingTop: 8,
    },
    iconType: 'circle' as const,
    iconSize: 8,
  };
}

/** The 75% R22 threshold line, used across every attendance chart. */
export function thresholdLineProps(value = 75) {
  return {
    y: value,
    stroke: semanticColor('critical'),
    strokeDasharray: '4 4',
    strokeWidth: 1,
    label: {
      value: `${value}% threshold`,
      position: 'right' as const,
      fill: semanticColor('critical'),
      fontSize: 10,
      fontFamily: cssVar('--sc-font-data', 'monospace'),
    },
  };
}
