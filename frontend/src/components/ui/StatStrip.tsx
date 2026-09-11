import { motion } from 'framer-motion';
import type { LucideIcon } from 'lucide-react';
import { cn } from '@/utils/cn';
import { useCountUp } from '@/hooks/useCountUp';
import { useMotionPresets } from '@/utils/motion';
import { Sparkline } from './Sparkline';
import { StatusPill } from './StatusPill';
import type { Tone } from '@/utils/statusTone';

/**
 * T3.2 — replaces the decorative hero banner.
 *
 * Nearly every admin page opened with the same block: a gradient medallion
 * wrapping a 20px icon, two blurred radial glows, and a restatement of the page
 * title. It occupied the most valuable space on the screen and carried no
 * information.
 *
 * Same footprint, real content: the page's one defining number, a trend, and
 * the live state. Grievance Desk's medallion becomes
 * "12 SLA breaches · 85 open · median 3.2 days" with a 60-day line.
 */

export interface StatStripStat {
  label: string;
  value: string | number;
  tone?: Tone;
}

export interface StatStripProps {
  /** The single number that defines this page. */
  headline: { label: string; value: number | string; unit?: string; tone?: Tone };
  /** Supporting figures, shown to the right of the headline. Keep to 2-4. */
  stats?: StatStripStat[];
  /** Live status of the subsystem this page manages. */
  status?: { value: string; label?: string; tone?: Tone; pulse?: boolean };
  /** Trend behind the headline number. */
  series?: number[];
  icon?: LucideIcon;
  /** One line of genuine context. Not a restatement of the page title. */
  note?: string;
  className?: string;
}

const TONE_TEXT: Record<Tone, string> = {
  ok: 'text-ok',
  attention: 'text-attention',
  critical: 'text-critical',
  info: 'text-info',
  neutral: 'text-content',
};

const SPARK_TONE: Record<Tone, 'accent' | 'ok' | 'attention' | 'critical' | 'neutral'> = {
  ok: 'ok',
  attention: 'attention',
  critical: 'critical',
  info: 'accent',
  neutral: 'neutral',
};

export function StatStrip({
  headline,
  stats = [],
  status,
  series,
  icon: Icon,
  note,
  className,
}: StatStripProps): JSX.Element {
  const { rise } = useMotionPresets();
  const tone = headline.tone ?? 'neutral';
  const isNumeric = typeof headline.value === 'number' && Number.isFinite(headline.value);
  const animated = useCountUp(isNumeric ? (headline.value as number) : 0);

  const display = isNumeric
    ? Math.round(animated).toLocaleString()
    : String(headline.value);

  return (
    <motion.section
      variants={rise}
      initial="hidden"
      animate="visible"
      aria-label={`${headline.label} summary`}
      className={cn(
        'flex flex-wrap items-center gap-x-s8 gap-y-s4 rounded-card border border-line bg-surface px-s6 py-s4 shadow-e1',
        className
      )}
    >
      {/* Headline */}
      <div className="flex items-center gap-s3">
        {Icon && (
          <Icon
            aria-hidden="true"
            className={cn('size-icon-section shrink-0', TONE_TEXT[tone])}
          />
        )}
        <div>
          <p className="eyebrow">{headline.label}</p>
          <p className={cn('font-display text-3xl font-bold leading-none tabular', TONE_TEXT[tone])}>
            {display}
            {headline.unit && (
              <span className="ml-1 text-xl font-semibold text-content-3">{headline.unit}</span>
            )}
          </p>
        </div>
      </div>

      {series && series.length > 1 && (
        <Sparkline
          data={series}
          tone={SPARK_TONE[tone]}
          width={140}
          height={38}
          ariaLabel={`${headline.label} trend`}
          className="shrink-0"
        />
      )}

      {/* Supporting figures, separated by rules rather than boxes */}
      {stats.length > 0 && (
        <dl className="flex flex-wrap items-center gap-x-s6 gap-y-s2">
          {stats.map((stat) => (
            <div key={stat.label} className="border-l border-line pl-s4">
              <dt className="eyebrow">{stat.label}</dt>
              <dd
                className={cn(
                  'font-display text-lg font-semibold tabular',
                  TONE_TEXT[stat.tone ?? 'neutral']
                )}
              >
                {typeof stat.value === 'number' ? stat.value.toLocaleString() : stat.value}
              </dd>
            </div>
          ))}
        </dl>
      )}

      <div className="ml-auto flex items-center gap-s3">
        {note && <p className="max-w-prose text-xs text-content-3">{note}</p>}
        {status && (
          <StatusPill
            status={status.value}
            label={status.label}
            tone={status.tone}
            pulse={status.pulse}
            size="md"
          />
        )}
      </div>
    </motion.section>
  );
}

StatStrip.displayName = 'StatStrip';
export default StatStrip;
