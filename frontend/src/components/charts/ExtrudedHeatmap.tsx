import { useMemo, useState } from 'react';
import { cn } from '@/utils/cn';

/**
 * T5.8 — attendance calendar with extruded day cells.
 *
 * Height encodes attendance rate alongside colour, so a bad week reads as a
 * dip in the surface rather than only as a shade the eye has to decode. Built
 * entirely from CSS 3D transforms — no WebGL, no Three.js, so it costs
 * effectively nothing next to the 215KB an R3F scene needs.
 *
 * Deliberately additive: the existing flat `HeatmapCalendar` is still used by
 * the student portal and is untouched.
 */

export interface HeatmapDay {
  date: string;
  /** 0-100. Null renders as a non-teaching day. */
  attendance_pct: number | null;
}

export interface ExtrudedHeatmapProps {
  days: HeatmapDay[];
  /** Threshold below which a day is critical. R22 is 75. */
  threshold?: number;
  /** Tilt of the surface in degrees. 0 renders flat. */
  angle?: number;
  className?: string;
}

const WEEKDAY_LABELS = ['M', 'T', 'W', 'T', 'F', 'S'];

function toneFor(pct: number, threshold: number): string {
  if (pct >= threshold + 15) return 'var(--sc-ok)';
  if (pct >= threshold) return 'var(--sc-viz-3)';
  if (pct >= threshold - 10) return 'var(--sc-attention)';
  return 'var(--sc-critical)';
}

export function ExtrudedHeatmap({
  days,
  threshold = 75,
  angle = 52,
  className,
}: ExtrudedHeatmapProps): JSX.Element {
  const [hovered, setHovered] = useState<HeatmapDay | null>(null);

  // Group into columns of six (Mon-Sat), which is this institution's week.
  const weeks = useMemo(() => {
    const out: HeatmapDay[][] = [];
    for (let i = 0; i < days.length; i += 6) out.push(days.slice(i, i + 6));
    return out;
  }, [days]);

  const average = useMemo(() => {
    const valid = days.filter((d) => d.attendance_pct !== null);
    if (valid.length === 0) return 0;
    return valid.reduce((sum, d) => sum + (d.attendance_pct ?? 0), 0) / valid.length;
  }, [days]);

  return (
    <div className={cn('flex flex-col gap-s3', className)}>
      <div className="flex items-baseline justify-between">
        <p className="eyebrow">Attendance surface · last {days.length} days</p>
        <p className="font-data text-2xs text-content-3">
          avg <span className="font-semibold text-content">{average.toFixed(1)}%</span> · height = rate
        </p>
      </div>

      <div
        className="relative overflow-x-auto py-s6"
        style={{ perspective: '1200px' }}
      >
        {/* .heatmap-surface carries the tilt so a media query can flatten it
            on narrow screens and under reduced motion. */}
        <div
          className="heatmap-surface flex gap-1"
          style={{ '--hm-angle': `${angle}deg` } as React.CSSProperties}
        >
          {weeks.map((week, weekIndex) => (
            <div key={weekIndex} className="flex flex-col gap-1">
              {WEEKDAY_LABELS.map((_, dayIndex) => {
                const day = week[dayIndex];
                if (!day || day.attendance_pct === null) {
                  return (
                    <span
                      key={dayIndex}
                      className="h-3 w-3 rounded-[2px] border border-line-soft bg-surface-2"
                    />
                  );
                }

                const pct = day.attendance_pct;
                // Extrusion is proportional to the shortfall from full
                // attendance, capped so one perfect week does not tower.
                const depth = Math.max(1, Math.round((pct / 100) * 22));
                const colour = toneFor(pct, threshold);

                return (
                  <span
                    key={dayIndex}
                    onMouseEnter={() => setHovered(day)}
                    onMouseLeave={() => setHovered(null)}
                    title={`${day.date} — ${pct}%`}
                    className="relative h-3 w-3 rounded-[2px]"
                    style={{
                      background: colour,
                      transform: `translateZ(${depth}px)`,
                      // The side wall: a darker inset that reads as the
                      // extruded face without a second element.
                      boxShadow: `0 ${Math.round(depth / 3)}px 0 -1px color-mix(in srgb, ${colour} 55%, black)`,
                    }}
                  />
                );
              })}
            </div>
          ))}
        </div>

        {hovered && (
          <div className="pointer-events-none absolute left-s4 top-s2 rounded-control border border-line bg-surface px-s3 py-s1 shadow-e2">
            <p className="font-data text-2xs text-content-3">{hovered.date}</p>
            <p className="font-display text-sm font-semibold text-content">
              {hovered.attendance_pct}%
            </p>
          </div>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-s3 font-data text-2xs text-content-3">
        <span className="flex items-center gap-s1">
          <span className="h-2 w-2 rounded-[2px]" style={{ background: 'var(--sc-critical)' }} />
          below {threshold - 10}%
        </span>
        <span className="flex items-center gap-s1">
          <span className="h-2 w-2 rounded-[2px]" style={{ background: 'var(--sc-attention)' }} />
          at risk
        </span>
        <span className="flex items-center gap-s1">
          <span className="h-2 w-2 rounded-[2px]" style={{ background: 'var(--sc-viz-3)' }} />
          meets {threshold}%
        </span>
        <span className="flex items-center gap-s1">
          <span className="h-2 w-2 rounded-[2px]" style={{ background: 'var(--sc-ok)' }} />
          strong
        </span>
      </div>
    </div>
  );
}

ExtrudedHeatmap.displayName = 'ExtrudedHeatmap';
export default ExtrudedHeatmap;
