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
  effective_from?: string;
}

export const useTimetable = (branch: string, year: string, section: string) => {
  return useQuery<TimetableSlotApi[]>({
    queryKey: ['timetable', branch, year, section],
    queryFn: async () =>
      (await api.get<TimetableSlotApi[]>(ENDPOINTS.TIMETABLE.BASE, {
        params: { branch, year, section },
      })).data,
    staleTime: 300000, // 5 min
  });
};
