import { REVIEW_WEEKS } from '@/utils/constants';

type ReviewWeek = 4 | 8 | 12 | 15;

export interface CurrentReviewWeekState {
  week: ReviewWeek | null;
  daysUntilNext: number;
  nextWeek: number;
}

const MS_PER_DAY = 24 * 60 * 60 * 1000;

const REVIEW_WEEK_VALUES = REVIEW_WEEKS.filter(
  (week): week is ReviewWeek => week === 4 || week === 8 || week === 12 || week === 15
);

function startOfDay(input: Date): Date {
  return new Date(input.getFullYear(), input.getMonth(), input.getDate());
}

export function getCurrentReviewWeek(semesterStartDate: string): CurrentReviewWeekState {
  const parsedStart = new Date(semesterStartDate);
  if (Number.isNaN(parsedStart.getTime())) {
    return { week: null, daysUntilNext: 0, nextWeek: REVIEW_WEEK_VALUES[0] };
  }

  const semesterStart = startOfDay(parsedStart);
  const today = startOfDay(new Date());

  for (const reviewWeek of REVIEW_WEEK_VALUES) {
    const windowStart = new Date(semesterStart.getTime() + (reviewWeek - 1) * 7 * MS_PER_DAY);
    const windowEndExclusive = new Date(windowStart.getTime() + 7 * MS_PER_DAY);

    if (today >= windowStart && today < windowEndExclusive) {
      return {
        week: reviewWeek,
        daysUntilNext: 0,
        nextWeek: reviewWeek,
      };
    }

    if (today < windowStart) {
      const daysUntilNext = Math.max(0, Math.ceil((windowStart.getTime() - today.getTime()) / MS_PER_DAY));
      return {
        week: null,
        daysUntilNext,
        nextWeek: reviewWeek,
      };
    }
  }

  return {
    week: null,
    daysUntilNext: 0,
    nextWeek: REVIEW_WEEK_VALUES[REVIEW_WEEK_VALUES.length - 1],
  };
}
