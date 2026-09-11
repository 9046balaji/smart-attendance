/**
 * A frozen "today" for the demo dataset.
 *
 * Relative dates are everywhere in this product — SLA countdowns on the
 * Grievance Desk, "2 days ago" on the audit log, projected shortfall dates in
 * the student portal. If fixtures were generated against the real clock, the
 * 12 deliberately-breached SLA tickets would drift out of breach and the demo
 * would silently lose the red path it exists to show.
 */
export const DEMO_TODAY = new Date('2026-08-28T09:30:00.000Z');

export const DAY_MS = 24 * 60 * 60 * 1000;

export function daysAgo(days: number): Date {
  return new Date(DEMO_TODAY.getTime() - days * DAY_MS);
}

export function daysAhead(days: number): Date {
  return new Date(DEMO_TODAY.getTime() + days * DAY_MS);
}

export function minutesAgo(minutes: number): Date {
  return new Date(DEMO_TODAY.getTime() - minutes * 60 * 1000);
}

export function iso(date: Date): string {
  return date.toISOString();
}

/** `YYYY-MM-DD` — the shape the attendance and timetable endpoints use. */
export function isoDate(date: Date): string {
  return date.toISOString().slice(0, 10);
}

/** Working days only, walking backwards from the frozen today. */
export function recentWorkingDays(count: number): Date[] {
  const out: Date[] = [];
  let cursor = 0;
  while (out.length < count) {
    const day = daysAgo(cursor);
    const weekday = day.getUTCDay();
    if (weekday !== 0) out.push(day); // Sunday is the only non-working day here
    cursor += 1;
  }
  return out.reverse();
}

export const WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'] as const;
export type Weekday = (typeof WEEKDAYS)[number];
