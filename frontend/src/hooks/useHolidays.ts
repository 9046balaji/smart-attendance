import { useCallback, useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';

export type HolidayType = 'national' | 'state' | 'university' | 'exam_suspension' | string;

interface HolidayApiRecord {
  id: number;
  campus_id?: number | null;
  holiday_date: string;
  name: string;
  type?: HolidayType | null;
  created_at?: string | null;
}

export interface HolidayRecord {
  id: number;
  campusId: number | null;
  date: string;
  name: string;
  type: HolidayType;
  createdAt: string | null;
}

const EXAM_FREEZE_TYPE = 'exam_suspension';

function toDateKey(input: Date | string): string {
  if (typeof input === 'string') {
    return input.slice(0, 10);
  }
  const year = input.getFullYear();
  const month = `${input.getMonth() + 1}`.padStart(2, '0');
  const day = `${input.getDate()}`.padStart(2, '0');
  return `${year}-${month}-${day}`;
}

export function useHolidays() {
  const query = useQuery<HolidayApiRecord[]>({
    queryKey: ['holidays'],
    queryFn: async () => (await api.get<HolidayApiRecord[]>(ENDPOINTS.LEAVE_OD.HOLIDAYS)).data,
    staleTime: 24 * 60 * 60 * 1000,
    refetchOnWindowFocus: false,
  });

  const holidays = useMemo<HolidayRecord[]>(() => {
    return (query.data ?? []).map((holiday) => ({
      id: holiday.id,
      campusId: holiday.campus_id ?? null,
      date: holiday.holiday_date,
      name: holiday.name,
      type: holiday.type ?? 'university',
      createdAt: holiday.created_at ?? null,
    }));
  }, [query.data]);

  const holidaysByDate = useMemo(() => {
    const map = new Map<string, HolidayRecord[]>();
    for (const holiday of holidays) {
      const key = toDateKey(holiday.date);
      const bucket = map.get(key) ?? [];
      bucket.push(holiday);
      map.set(key, bucket);
    }
    return map;
  }, [holidays]);

  const isHoliday = useCallback(
    (date: Date | string): boolean => {
      return holidaysByDate.has(toDateKey(date));
    },
    [holidaysByDate]
  );

  const isExamPeriod = useCallback(
    (date: Date | string): boolean => {
      const entries = holidaysByDate.get(toDateKey(date)) ?? [];
      return entries.some((holiday) => holiday.type === EXAM_FREEZE_TYPE);
    },
    [holidaysByDate]
  );

  const getHolidaysOnDate = useCallback(
    (date: Date | string): HolidayRecord[] => holidaysByDate.get(toDateKey(date)) ?? [],
    [holidaysByDate]
  );

  return {
    holidays,
    isHoliday,
    isExamPeriod,
    getHolidaysOnDate,
    isLoading: query.isLoading,
    isError: query.isError,
  };
}
