/**
 * EligibilityBadge — UI-04
 * Renders a colour-coded pill badge based on the student's attendance percentage:
 *  ≥ 85%  → Safe (emerald)
 *  ≥ 75%  → Eligible (blue)
 *  ≥ 65%  → Conditional (amber)
 *   < 65% → At Risk (red)
 */

interface EligibilityBadgeProps {
  percentage: number;
}

export function EligibilityBadge({ percentage }: EligibilityBadgeProps) {
  const config =
    percentage >= 85
      ? {
          label: 'Safe',
          bg: 'bg-emerald-500/15',
          border: 'border-emerald-500/30',
          text: 'text-emerald-400',
          dot: 'bg-emerald-400',
        }
      : percentage >= 75
      ? {
          label: 'Eligible',
          bg: 'bg-blue-500/15',
          border: 'border-blue-500/30',
          text: 'text-blue-400',
          dot: 'bg-blue-400',
        }
      : percentage >= 65
      ? {
          label: 'Conditional',
          bg: 'bg-amber-500/15',
          border: 'border-amber-500/30',
          text: 'text-amber-400',
          dot: 'bg-amber-400',
        }
      : {
          label: 'At Risk',
          bg: 'bg-red-500/15',
          border: 'border-red-500/30',
          text: 'text-red-400',
          dot: 'bg-red-400',
        };

  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-semibold ${config.bg} ${config.border} ${config.text}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${config.dot}`} />
      {config.label}
    </span>
  );
}
