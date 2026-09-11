import { cn } from '@/utils/cn';
import { toneForStatus, humanizeStatus, type Tone } from '@/utils/statusTone';

/**
 * T3.5 — the single semantic map for status strings.
 *
 * Before this, "at risk" was `rose-500` on one screen and `#FF6B6B` on another,
 * and `absent` / `failed` / `breached` each got their own ad-hoc colour. Roughly
 * 40 hand-rolled pills across the app collapse into this.
 *
 * Colour here is *semantic only* — it never uses the brand accent. A pill that
 * is violet would read as "branded", not as "this needs attention".
 *
 * The status->tone table lives in utils/statusTone.ts: a module exporting both
 * a component and plain functions breaks React Fast Refresh.
 */

const TONE_CLASS: Record<Tone, string> = {
  ok: 'text-ok border-ok-line bg-ok-soft',
  attention: 'text-attention border-attention-line bg-attention-soft',
  critical: 'text-critical border-critical-line bg-critical-soft',
  info: 'text-info border-info-line bg-info-soft',
  neutral: 'text-neutral border-neutral-line bg-neutral-soft',
};

const DOT_CLASS: Record<Tone, string> = {
  ok: 'bg-ok',
  attention: 'bg-attention',
  critical: 'bg-critical',
  info: 'bg-info',
  neutral: 'bg-neutral',
};

export interface StatusPillProps {
  /** Raw status string from the API. Mapped to a tone automatically. */
  status: string;
  /** Overrides the derived tone when a caller knows better. */
  tone?: Tone;
  /** Overrides the humanised label. */
  label?: string;
  /** Live states (a running session, an online node) earn the pulsing dot. */
  pulse?: boolean;
  size?: 'sm' | 'md';
  className?: string;
}

export function StatusPill({
  status,
  tone,
  label,
  pulse = false,
  size = 'sm',
  className,
}: StatusPillProps): JSX.Element {
  const resolved = tone ?? toneForStatus(status);
  const text = label ?? humanizeStatus(status);

  return (
    <span
      className={cn(
        'inline-flex items-center gap-s1 rounded-pill border font-data font-semibold whitespace-nowrap',
        size === 'sm' ? 'px-s2 py-0.5 text-2xs' : 'px-s3 py-1 text-xs',
        TONE_CLASS[resolved],
        className
      )}
    >
      <span
        aria-hidden="true"
        className={cn(
          'h-1.5 w-1.5 shrink-0 rounded-pill',
          DOT_CLASS[resolved],
          pulse && 'animate-pulse'
        )}
      />
      {text}
    </span>
  );
}

StatusPill.displayName = 'StatusPill';
export default StatusPill;
