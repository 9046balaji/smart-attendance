import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import type { AttendanceEvent, Session } from '@/types/api';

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

export function useSessions(filters: SessionFilters) {
  return useQuery<Session[]>({
    queryKey: ['sessions', filters],
    queryFn: async () => (await api.get<Session[]>(ENDPOINTS.SESSIONS.LIST, { params: filters })).data,
    refetchInterval: 30000,
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });
}

export function useCreateSession() {
  const queryClient = useQueryClient();
  return useMutation<Session, Error, CreateSessionPayload>({
    mutationFn: async (data) => (await api.post<Session>(ENDPOINTS.SESSIONS.CREATE, data)).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['sessions'] });
    },
  });
}

export function useEndSession() {
  const queryClient = useQueryClient();
  return useMutation<Session, Error, { sessionId: string; backfillAbsent?: boolean }>({
    mutationFn: async ({ sessionId, backfillAbsent }) =>
      (await api.patch<Session>(ENDPOINTS.SESSIONS.END(sessionId), { backfill_absent: backfillAbsent })).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['sessions'] });
    },
  });
}

export function useSessionAttendance(sessionId: string | null) {
  return useQuery<AttendanceEvent[]>({
    queryKey: ['sessions', sessionId, 'attendance'],
    queryFn: async () => (await api.get<AttendanceEvent[]>(ENDPOINTS.SESSIONS.ATTENDANCE(sessionId as string))).data,
    enabled: !!sessionId,
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });
}
