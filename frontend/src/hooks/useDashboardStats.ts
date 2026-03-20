import { useQuery } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import type { DashboardStats } from '@/types/api';

export interface AttendanceRates {
  today: number;
  week: number;
  month: number;
}

export interface ActivityEvent {
  id: string | number;
  student_name?: string;
  student_id?: string;
  room_name?: string;
  timestamp?: string;
  confidence?: number;
  [key: string]: unknown;
}

export function useDashboardStats() {
  return useQuery<DashboardStats>({
    queryKey: ['dashboard', 'stats'],
    queryFn: async () => (await api.get<DashboardStats>(ENDPOINTS.DASHBOARD.STATS)).data,
    refetchInterval: Number(import.meta.env.VITE_REFRESH_INTERVAL_OVERVIEW ?? 15000),
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });
}

export function useAttendanceRates() {
  return useQuery<AttendanceRates>({
    queryKey: ['dashboard', 'rates'],
    queryFn: async () => (await api.get<AttendanceRates>(ENDPOINTS.DASHBOARD.ATTENDANCE_RATES)).data,
    refetchInterval: 15000,
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });
}

export function useActivityFeed(limit = 20) {
  return useQuery<ActivityEvent[]>({
    queryKey: ['dashboard', 'events', limit],
    queryFn: async () => {
      const data = (await api.get<ActivityEvent[]>(ENDPOINTS.DASHBOARD.EVENTS, { params: { limit } })).data;
      return data.slice(0, limit);
    },
    refetchInterval: 15000,
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });
}
