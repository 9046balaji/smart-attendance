import { isValidElement, type ReactNode } from 'react';
import { motion } from 'framer-motion';
import { ArrowDownRight, ArrowUpRight, Minus, type LucideIcon } from 'lucide-react';
import { cn } from '@/utils/cn';
import { useCountUp } from '@/hooks/useCountUp';
import { useMotionPresets } from '@/utils/motion';
import { Sparkline } from './Sparkline';
import type { Tone } from '@/utils/statusTone';

/**
 * T3.3 — the KPI tile, rebuilt. Roughly 120 hand-rolled variants across the app
 * collapse into this.
 *
 * Information-design rules baked in, from the Surface Plan:
 *   - The *value* is neutral. Only the delta chip and the state accent carry
 *     semantic colour, so what needs attention reads at a glance instead of
 *     every tile shouting.
 *   - The corner glyph is 16px (`size-icon-control`), not a 48px medallion.
 *   - Numbers are tabular and count up, so a refetch reads as a change.
 */

/**
 * DEPRECATED props from the pre-token MetricCard, still used by ~40 call sites
 * across 11 files. Mapped onto the new API below so nothing breaks mid-
 * migration; remove once Phase 7 has converted the last caller.
 */
export interface LegacyMetricCardProps {
  /** @deprecated use `label` */
  title?: string;
  /** @deprecated use `tone` — glow was decorative, tone is semantic */
  glow?: 'cyan' | 'violet' | 'green' | 'red' | 'amber';
  /** @deprecated use `delta` + `deltaLabel` */
  trend?: { value: number; label?: string; up?: boolean };
  /** @deprecated render a `<Skeleton/>` at the call site instead */
  loading?: boolean;
  /** @deprecated no direct replacement; fold into `label` or `deltaLabel` */
  subtitle?: string;
}

export interface MetricCardProps extends LegacyMetricCardProps {
  label?: string;
  value: number | string;
  /** Rendered after the value, e.g. '%' or '/ 64'. */
  unit?: string;
  /** Period-over-period change. Sign drives the arrow. */
  delta?: number;
  /** For metrics where down is good (absences, breaches, latency). */
  invertDelta?: boolean;
  deltaLabel?: string;
  /** A Lucide component (preferred) or a rendered node (legacy call sites). */
  icon?: LucideIcon | ReactNode;
  /** Semantic state of the metric itself — drives the left rule and glyph. */
  tone?: Tone;
  /** Series for the sparkline. Omit for a plain tile. */
  series?: number[];
  /** Decimal places for numeric values. */
  precision?: number;
  onClick?: () => void;
  className?: string;
}

const TONE_ACCENT: Record<Tone, string> = {
  ok: 'text-ok',
  attention: 'text-attention',
  critical: 'text-critical',
  info: 'text-info',
  neutral: 'text-content-3',
};

const TONE_RULE: Record<Tone, string> = {
  ok: 'bg-ok',
  attention: 'bg-attention',
  critical: 'bg-critical',
  info: 'bg-info',
  neutral: 'bg-line-strong',
};

const SPARK_TONE: Record<Tone, 'accent' | 'ok' | 'attention' | 'critical' | 'neutral'> = {
  ok: 'ok',
  attention: 'attention',
  critical: 'critical',
  info: 'accent',
  neutral: 'neutral',
};

function formatValue(value: number | string, precision: number): string {
  if (typeof value === 'string') return value;
  if (!Number.isFinite(value)) return '—';
  return value.toLocaleString(undefined, {
    minimumFractionDigits: precision,
    maximumFractionDigits: precision,
  });
}

/** The decorative `glow` colours mapped to their nearest semantic meaning. */
const GLOW_TO_TONE: Record<NonNullable<LegacyMetricCardProps['glow']>, Tone> = {
  cyan: 'info',
  violet: 'info',
  green: 'ok',
  amber: 'attention',
  red: 'critical',
};

export function MetricCard({
  label,
  value,
  unit,
  delta,
  invertDelta = false,
  deltaLabel,
  icon,
  tone,
  series,
  precision = 0,
  onClick,
  className,
  // legacy
  title,
  glow,
  trend,
  loading,
  subtitle,
}: MetricCardProps): JSX.Element {
  const { rise } = useMotionPresets();

  // ── Legacy prop reconciliation ──────────────────────────────────────────
  const resolvedLabel = label ?? title ?? '';
  const resolvedTone: Tone = tone ?? (glow ? GLOW_TO_TONE[glow] : 'neutral');
  const resolvedDelta = delta ?? (trend ? (trend.up === false ? -trend.value : trend.value) : undefined);
  const resolvedDeltaLabel = deltaLabel ?? trend?.label ?? subtitle;

  // `icon` accepts a Lucide component (new) or an already-rendered node (old).
  const iconNode: ReactNode = isValidElement(icon)
    ? icon
    : typeof icon === 'function'
      ? (() => {
          const Glyph = icon as LucideIcon;
          return <Glyph aria-hidden="true" className={cn('size-icon-control shrink-0', TONE_ACCENT[resolvedTone])} />;
        })()
      : null;

  const isNumeric = typeof value === 'number' && Number.isFinite(value);
  const animated = useCountUp(isNumeric ? value : 0);
  const display = formatValue(isNumeric ? animated : value, precision);

  // "Good" depends on the metric: a rising absence count is bad, a rising
  // attendance rate is good. Without invertDelta every delta reads as positive.
  const deltaIsGood =
    resolvedDelta === undefined ? null : invertDelta ? resolvedDelta < 0 : resolvedDelta > 0;
  const DeltaIcon =
    resolvedDelta === undefined || resolvedDelta === 0
      ? Minus
      : resolvedDelta > 0
        ? ArrowUpRight
        : ArrowDownRight;

  const Wrapper = onClick ? motion.button : motion.div;

  if (loading) {
    return (
      <div
        className={cn(
          'shimmer relative h-[104px] overflow-hidden rounded-card border border-line bg-surface',
          className
        )}
        aria-busy="true"
        aria-label={`${resolvedLabel} loading`}
      />
    );
  }

  return (
    <Wrapper
      variants={rise}
      {...(onClick ? { type: 'button' as const, onClick } : {})}
      className={cn(
        'relative flex flex-col justify-between overflow-hidden rounded-card border border-line bg-surface p-s4 text-left shadow-e1',
        onClick &&
          'cursor-pointer transition-shadow duration-micro ease-out hover:border-line-strong hover:shadow-e2',
        className
      )}
    >
      {/* Semantic rule — the tile's state without colouring the number. */}
      <span aria-hidden="true" className={cn('absolute inset-y-0 left-0 w-0.5', TONE_RULE[resolvedTone])} />

      <div className="flex items-start justify-between gap-s2">
        <span className="eyebrow">{resolvedLabel}</span>
        {iconNode && (
          <span className={cn('shrink-0 [&>svg]:size-icon-control', TONE_ACCENT[resolvedTone])}>
            {iconNode}
          </span>
        )}
      </div>

      <div className="mt-s3 flex items-end justify-between gap-s3">
        <div className="min-w-0">
          <p className="font-display text-2xl font-bold leading-none text-content tabular">
            {display}
            {unit && <span className="ml-1 text-lg font-semibold text-content-3">{unit}</span>}
          </p>

          {resolvedDelta !== undefined ? (
            <p
              className={cn(
                'mt-s2 inline-flex items-center gap-1 font-data text-2xs font-semibold',
                deltaIsGood === null ? 'text-content-3' : deltaIsGood ? 'text-ok' : 'text-critical'
              )}
            >
              <DeltaIcon aria-hidden="true" className="size-icon-inline" />
              {Math.abs(resolvedDelta).toLocaleString(undefined, { maximumFractionDigits: 1 })}
              {resolvedDeltaLabel && (
                <span className="font-normal text-content-3">{resolvedDeltaLabel}</span>
              )}
            </p>
          ) : (
            resolvedDeltaLabel && (
              <p className="mt-s2 text-2xs text-content-3">{resolvedDeltaLabel}</p>
            )
          )}
        </div>

        {series && series.length > 1 && (
          <Sparkline
            data={series}
            tone={SPARK_TONE[resolvedTone]}
            width={92}
            height={30}
            ariaLabel={`${resolvedLabel} trend`}
            className="shrink-0"
          />
        )}
      </div>
    </Wrapper>
  );
}

MetricCard.displayName = 'MetricCard';
export default MetricCard;
