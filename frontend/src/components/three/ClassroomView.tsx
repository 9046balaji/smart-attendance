import { lazy, useMemo, useState } from 'react';
import { Scene3D } from './Scene3D';
import { StatusPill } from '@/components/ui/StatusPill';
import { cn } from '@/utils/cn';
import type { Seat, SeatState } from './ClassroomScene';

/**
 * Pairs the classroom occupancy scene with its non-WebGL fallback.
 *
 * The fallback is the same seating plan drawn as a CSS grid — a lecturer on a
 * tablet still sees that the back two rows are empty, just without the depth.
 */

const ClassroomScene = lazy(() => import('./ClassroomScene'));

export type { Seat, SeatState };

const SEAT_CLASS: Record<SeatState, string> = {
  present: 'bg-ok',
  late: 'bg-attention',
  absent: 'bg-critical',
  unrecognised: 'bg-accent animate-pulse',
  empty: 'bg-surface-3',
};

const SEAT_LABEL: Record<SeatState, string> = {
  present: 'Present',
  late: 'Late',
  absent: 'Absent',
  unrecognised: 'Needs review',
  empty: 'Empty seat',
};

function SeatPlan({ seats }: { seats: Seat[] }): JSX.Element {
  const columns = Math.max(...seats.map((s) => s.column), 0) + 1;

  return (
    <div className="flex h-full flex-col gap-s3 p-s4">
      <p className="eyebrow">Front of room</p>
      <div
        className="grid flex-1 content-start gap-1"
        style={{ gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))` }}
      >
        {seats.map((seat) => (
          <span
            key={seat.id}
            title={`${seat.student_name ?? 'Empty'} — ${SEAT_LABEL[seat.state]}`}
            className={cn('aspect-square rounded-sm', SEAT_CLASS[seat.state])}
          />
        ))}
      </div>
      <p className="font-data text-2xs text-content-3">
        Room view needs WebGL — showing the seating plan instead.
      </p>
    </div>
  );
}

export function ClassroomView({
  seats,
  height = 380,
  className,
}: {
  seats: Seat[];
  height?: number;
  className?: string;
}): JSX.Element {
  const [hover, setHover] = useState<{ seat: Seat; x: number; y: number } | null>(null);

  const counts = useMemo(() => {
    const tally: Record<SeatState, number> = {
      present: 0, late: 0, absent: 0, unrecognised: 0, empty: 0,
    };
    for (const seat of seats) tally[seat.state] += 1;
    return tally;
  }, [seats]);

  return (
    <div className={cn('flex flex-col gap-s3', className)}>
      <div className="flex flex-wrap items-center gap-s2">
        <StatusPill status="present" label={`${counts.present} present`} />
        {counts.late > 0 && <StatusPill status="late" label={`${counts.late} late`} />}
        {counts.absent > 0 && <StatusPill status="absent" label={`${counts.absent} absent`} />}
        {counts.unrecognised > 0 && (
          <StatusPill
            status="pending"
            tone="info"
            label={`${counts.unrecognised} need review`}
            pulse
          />
        )}
      </div>

      <div className="relative">
        <Scene3D
          label={`Classroom occupancy: ${counts.present} of ${seats.length} seats filled`}
          height={height}
          fallback={<SeatPlan seats={seats} />}
        >
          <ClassroomScene seats={seats} onHover={setHover} />
        </Scene3D>

        {hover && hover.seat.state !== 'empty' && (
          <div
            className="pointer-events-none absolute z-10 -translate-x-1/2 -translate-y-full rounded-control border border-line bg-surface px-s3 py-s2 shadow-e3"
            style={{ left: `${hover.x * 100}%`, top: `${hover.y * 100}%` }}
          >
            <p className="font-display text-xs font-semibold text-content">
              {hover.seat.student_name ?? 'Unmatched face'}
            </p>
            <p className="font-data text-2xs text-content-3">
              {hover.seat.roll_no ?? '—'} · {SEAT_LABEL[hover.seat.state]}
            </p>
            {hover.seat.confidence !== undefined && (
              <p className="font-data text-2xs text-content-2">
                match {(hover.seat.confidence * 100).toFixed(0)}%
              </p>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

ClassroomView.displayName = 'ClassroomView';
export default ClassroomView;
