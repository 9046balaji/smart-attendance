import { useId } from 'react';
import { cn } from '@/utils/cn';

/**
 * A sparkline with an area fill, a baseline and an emphasised endpoint.
 *
 * Hand-drawn SVG rather than Recharts: these render dozens at a time inside KPI
 * cards, and a full chart runtime per tile is wasteful. Recharts stays for real
 * charts with axes and tooltips.
 */

export interface SparklineProps {
  data: number[];
  /** Semantic tone drives the stroke. Defaults to the brand accent. */
  tone?: 'accent' | 'ok' | 'attention' | 'critical' | 'neutral';
  width?: number;
  height?: number;
  /** Draws a dot at the most recent value. */
  showEndpoint?: boolean;
  className?: string;
  ariaLabel?: string;
}

const STROKE: Record<NonNullable<SparklineProps['tone']>, string> = {
  accent: 'var(--sc-accent)',
  ok: 'var(--sc-ok)',
  attention: 'var(--sc-attention)',
  critical: 'var(--sc-critical)',
  neutral: 'var(--sc-neutral)',
};

export function Sparkline({
  data,
  tone = 'accent',
  width = 120,
  height = 32,
  showEndpoint = true,
  className,
  ariaLabel,
}: SparklineProps): JSX.Element | null {
  const gradientId = useId();

  if (!data || data.length < 2) return null;

  const min = Math.min(...data);
  const max = Math.max(...data);
  // A flat series would divide by zero and collapse to the top edge; centre it.
  const range = max - min || 1;
  const stepX = width / (data.length - 1);
  const pad = 2;
  const usableHeight = height - pad * 2;

  const points = data.map((value, index) => {
    const x = index * stepX;
    const y = pad + usableHeight - ((value - min) / range) * usableHeight;
    return [x, y] as const;
  });

  const line = points.map(([x, y], i) => `${i === 0 ? 'M' : 'L'}${x.toFixed(2)},${y.toFixed(2)}`).join(' ');
  const area = `${line} L${width},${height} L0,${height} Z`;
  const [lastX, lastY] = points[points.length - 1];
  const stroke = STROKE[tone];

  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      width={width}
      height={height}
      preserveAspectRatio="none"
      role="img"
      aria-label={ariaLabel ?? `Trend, ${data.length} points, latest ${data[data.length - 1]}`}
      className={cn('overflow-visible', className)}
    >
      <defs>
        <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={stroke} stopOpacity="0.22" />
          <stop offset="100%" stopColor={stroke} stopOpacity="0" />
        </linearGradient>
      </defs>

      <path d={area} fill={`url(#${gradientId})`} />
      <path
        d={line}
        fill="none"
        stroke={stroke}
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
        vectorEffect="non-scaling-stroke"
      />
      {showEndpoint && (
        <circle cx={lastX} cy={lastY} r="2.5" fill={stroke} vectorEffect="non-scaling-stroke" />
      )}
    </svg>
  );
}

Sparkline.displayName = 'Sparkline';
export default Sparkline;
