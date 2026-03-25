import { useMemo } from 'react';
import { ArrowRight, CalendarClock, CheckCircle2, AlertTriangle } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { getCurrentReviewWeek } from '@/utils/reviewWeeks';

interface ReviewWeekBadgeProps {
  semesterStartDate: string;
  completedWeeks?: number[];
  className?: string;
}

export function ReviewWeekBadge({ semesterStartDate, completedWeeks = [], className = '' }: ReviewWeekBadgeProps): JSX.Element {
  const navigate = useNavigate();

  const state = useMemo(
    () => getCurrentReviewWeek(semesterStartDate),
    [semesterStartDate]
  );

  const completedSet = useMemo(() => new Set(completedWeeks), [completedWeeks]);
  const checkpointWeek = state.week ?? state.nextWeek;
  const isCompleted = completedSet.has(checkpointWeek);

  const visualState = useMemo(() => {
    if (state.week) {
      return isCompleted ? 'green' : 'red';
    }
    if (state.daysUntilNext > 0 && state.daysUntilNext < 7) {
      return 'amber';
    }
    return isCompleted ? 'green' : 'amber';
  }, [isCompleted, state.daysUntilNext, state.week]);

  const palette =
    visualState === 'red'
      ? 'border-red-500/40 bg-red-500/15 text-red-100'
      : visualState === 'amber'
        ? 'border-amber-400/40 bg-amber-500/15 text-amber-100'
        : 'border-emerald-500/40 bg-emerald-500/15 text-emerald-100';

  const title =
    visualState === 'green'
      ? `Week ${checkpointWeek} Review - Complete`
      : state.week
        ? `Week ${state.week} Review - Action Required`
        : `Week ${state.nextWeek} Review - Upcoming`;

  const subtitle =
    state.week
      ? 'Current review window is active for this checkpoint.'
      : state.daysUntilNext > 0
        ? `Review window opens in ${state.daysUntilNext} day${state.daysUntilNext === 1 ? '' : 's'}.`
        : 'Set semester start date to activate week-based review tracking.';

  const Icon =
    visualState === 'green' ? CheckCircle2 : visualState === 'red' ? AlertTriangle : CalendarClock;

  return (
    <div className={`rounded-xl border ${palette} p-4 ${className}`}>
      <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <div className="flex items-start gap-3">
          <Icon className="mt-0.5 h-5 w-5 shrink-0" />
          <div>
            <p className="font-semibold">{title}</p>
            <p className="text-sm opacity-90">{subtitle}</p>
          </div>
        </div>

        <button
          type="button"
          onClick={() => navigate('/compliance')}
          className="inline-flex items-center justify-center rounded-lg border border-white/20 bg-black/20 px-3 py-2 text-sm font-medium hover:bg-black/30"
        >
          Go to Compliance <ArrowRight className="ml-2 h-4 w-4" />
        </button>
      </div>
    </div>
  );
}

ReviewWeekBadge.displayName = 'ReviewWeekBadge';
