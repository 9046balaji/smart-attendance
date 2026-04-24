import { useQuery } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';

export interface TimetableSlotApi {
  id: string;
  department: string;
  year: number;
  section: string;
  day_of_week: number;
  period?: number;
  start_time: string;
  end_time: string;
  subject_code: string;
  subject_name?: string;
  room_id: string;
  faculty_name?: string;
  is_lab: boolean;
  /** Number of consecutive periods this slot spans (default 1; labs may span 2) */
  span?: number;
  effective_from?: string;
}

/** Represents a break or lunch column in the timetable grid */
export interface TimetableBreakApi {
  kind: 'break' | 'lunch';
  /** Column index in the period sequence (used for ordering) */
  sortOrder: number;
  start_time: string;
  end_time: string;
}

export const useTimetable = (department: string, year: string, section: string) => {
  return useQuery<TimetableSlotApi[]>({
    queryKey: ['timetable', department, year, section],
    queryFn: async () =>
      (await api.get<TimetableSlotApi[]>(ENDPOINTS.TIMETABLE.BASE, {
        params: { department, year: Number(year), section },
      })).data,
    staleTime: 300000, // 5 min
  });
};
