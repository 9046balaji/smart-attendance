import type { DailyAttendanceRow } from './types';

export const asObject = (raw: unknown): Record<string, unknown> | null =>
  raw !== null && typeof raw === 'object' ? (raw as Record<string, unknown>) : null;

export const pickString = (obj: Record<string, unknown>, keys: string[], fallback = ''): string => {
  for (const key of keys) {
    const value = obj[key];
    if (typeof value === 'string' && value.trim()) return value;
  }
  return fallback;
};

export const normalizeDailyAttendance = (raw: unknown): DailyAttendanceRow[] => {
  if (!Array.isArray(raw)) return [];

  return raw
    .map((entry) => {
      const obj = asObject(entry);
      if (!obj) return null;

      const dateRaw = pickString(obj, ['date', 'session_date', 'created_at', 'timestamp'], '');
      const date = dateRaw ? new Date(dateRaw).toISOString().slice(0, 10) : '';

      return {
        date: date || '-',
        subject: pickString(obj, ['subject_name', 'subject_code', 'subject'], 'General'),
        session_type: pickString(obj, ['session_type'], 'L'),
        status: pickString(obj, ['status'], 'present').toLowerCase(),
      };
    })
    .filter((row): row is DailyAttendanceRow => row !== null);
};
