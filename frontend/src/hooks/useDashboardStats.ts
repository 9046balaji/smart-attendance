import { useQuery } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import type { DashboardStats } from '@/types/api';
import { useAuthStore } from '@/store/authStore';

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
  const { hasHydrated } = useAuthStore();
  return useQuery<DashboardStats>({
    queryKey: ['dashboard', 'stats'],
    queryFn: async () => (await api.get<DashboardStats>(ENDPOINTS.DASHBOARD.STATS)).data,
    enabled: hasHydrated,
    refetchInterval: Number(import.meta.env.VITE_REFRESH_INTERVAL_OVERVIEW ?? 15000),
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });
}

export function useAttendanceRates() {
  const { hasHydrated } = useAuthStore();
  return useQuery<AttendanceRates>({
    queryKey: ['dashboard', 'rates'],
    queryFn: async () => (await api.get<AttendanceRates>(ENDPOINTS.DASHBOARD.ATTENDANCE_RATES)).data,
    enabled: hasHydrated,
    refetchInterval: 15000,
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });
}

export function useActivityFeed(limit = 20) {
  const { hasHydrated } = useAuthStore();
  return useQuery<ActivityEvent[]>({
    queryKey: ['dashboard', 'events', limit],
    queryFn: async () => {
      const data = (await api.get<ActivityEvent[]>(ENDPOINTS.DASHBOARD.EVENTS, { params: { limit } })).data;
      return data.slice(0, limit);
    },
    enabled: hasHydrated,
    refetchInterval: 15000,
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });
}
