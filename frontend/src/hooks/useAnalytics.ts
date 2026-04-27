import { useQuery } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';

export interface DayOfWeekStats {
  avg_percentage: number;
  total_sessions: number;
}

export interface FacultyLoadEntry {
  subjects: Array<{
    subject_code: string;
    attendance_rate: number;
  }>;
  sections: Array<{
    section: string;
    attendance_rate: number;
  }>;
}

export interface WeeklyTrend {
  week_number: number;
  week_start: string;
  week_end: string;
  percentage: number;
  students_below_75: number;
  students_below_65: number;
  total_students: number;
  l_percentage?: number;
  t_percentage?: number;
  p_percentage?: number;
}

export interface PeriodStats {
  period: number;
  start_time: string;
  avg_percentage: number;
  sessions_conducted: number;
}

export function useWeeklyTrend(params: Record<string, unknown>) {
  return useQuery<WeeklyTrend[]>({
    queryKey: ['analytics', 'weekly', params],
    queryFn: async () => (await api.get<WeeklyTrend[]>(ENDPOINTS.ANALYTICS.WEEKLY_TREND, { params })).data,
    enabled: Object.keys(params).length > 0,
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });
}

export function useDayOfWeekStats(params: Record<string, unknown>) {
  return useQuery<DayOfWeekStats[]>({
    queryKey: ['analytics', 'dow', params],
    queryFn: async () => (await api.get<DayOfWeekStats[]>(ENDPOINTS.ANALYTICS.DAY_OF_WEEK, { params })).data,
    enabled: Object.keys(params).length > 0,
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });
}

export function usePeriodAnalysis(params: Record<string, unknown>) {
  return useQuery<PeriodStats[]>({
    queryKey: ['analytics', 'period', params],
    queryFn: async () => (await api.get<PeriodStats[]>(ENDPOINTS.ANALYTICS.PERIOD_ANALYSIS, { params })).data,
    enabled: Object.keys(params).length > 0,
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });
}
