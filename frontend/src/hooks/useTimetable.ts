import { useMutation, useQuery } from '@tanstack/react-query';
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
  span?: number;
  effective_from?: string;
}

export interface TimetableBreakApi {
  kind: 'break' | 'lunch';
  sortOrder: number;
  start_time: string;
  end_time: string;
}

export const useTimetable = (department: string, year: string, section: string) => {
  return useQuery<TimetableSlotApi[]>({
    queryKey: ['timetable', department, year, section],
    queryFn: async () => {
      try {
        const res = await api.get<TimetableSlotApi[]>(ENDPOINTS.TIMETABLE.BASE, {
          params: { department, year: Number(year), section },
        });
        return Array.isArray(res.data) ? res.data : [];
      } catch {
        return [];
      }
    },
    enabled: Boolean(department && section),
    staleTime: 300000,
    refetchOnWindowFocus: false,
  });
};

export interface SolveSubstitutionPayload {
  affected_slots: Record<string, unknown>[]
  candidate_faculty: Record<string, unknown>[]
  weekly_workloads?: Record<string, number>
  domain_overlaps?: Record<string, Record<string, number>>
}

export interface SolveSubstitutionResult {
  status: string
  assignments: Record<string, string>
  solver_used: string
}

export const useSolveTimetable = () => {
  return useMutation<SolveSubstitutionResult, Error, SolveSubstitutionPayload>({
    mutationFn: async (payload) => {
      const res = await api.post<SolveSubstitutionResult>(ENDPOINTS.TIMETABLE.SOLVE, payload)
      return res.data
    },
  })
}
