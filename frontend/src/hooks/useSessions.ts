import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import { adaptAttendanceEvents, adaptSession, adaptSessions } from '@/api/adapters';
import type { AttendanceEvent, Session } from '@/types/api';
import { useAuthStore } from '@/store/authStore';

export interface SessionFilters {
  status?: 'active' | 'ended' | 'scheduled';
  date?: string;
  department?: string;
  year?: number;
  section?: string;
  subject?: string;
}

export interface CreateSessionPayload {
  room_id: string;
  class_id: string;
  subject?: string | null;
}

export function useSessions(filters: SessionFilters = {}) {
  const { hasHydrated } = useAuthStore();
  return useQuery<Session[]>({
    queryKey: ['sessions', filters],
    queryFn: async () => {
      try {
        const res = await api.get(ENDPOINTS.SESSIONS.LIST, { params: filters });
        return Array.isArray(res.data) ? res.data : [];
      } catch {
        return [];
      }
    },
    select: (raw) => adaptSessions(raw),
    enabled: hasHydrated,
    refetchInterval: 30000,
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });
}

export function useCreateSession() {
  const queryClient = useQueryClient();
  return useMutation<Session, Error, CreateSessionPayload>({
    mutationFn: async (data) => {
      const raw = (await api.post(ENDPOINTS.SESSIONS.CREATE, data)).data;
      return adaptSession(raw);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['sessions'] });
    },
  });
}

export function useEndSession() {
  const queryClient = useQueryClient();
  return useMutation<Session, Error, { sessionId: string; backfillAbsent?: boolean }>({
    mutationFn: async ({ sessionId, backfillAbsent }) => {
      const raw = (await api.patch(ENDPOINTS.SESSIONS.END(sessionId), { backfill_absent: backfillAbsent })).data;
      return adaptSession(raw);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['sessions'] });
    },
  });
}

export function useSessionAttendance(sessionId: string | null) {
  return useQuery<AttendanceEvent[]>({
    queryKey: ['sessions', sessionId, 'attendance'],
    queryFn: async () => (await api.get(ENDPOINTS.SESSIONS.ATTENDANCE(sessionId as string))).data,
    select: (raw) => adaptAttendanceEvents(raw),
    enabled: !!sessionId,
    staleTime: 0,             // always refetch — live session data
    refetchInterval: 10_000,  // poll every 10 seconds during active sessions
    refetchOnWindowFocus: false,
  });
}
