import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import { adaptPaginatedAttendanceEvents } from '@/api/adapters';
import type { AttendanceEvent, PaginatedResponse } from '@/types/api';

export const OVERRIDE_HISTORY_QUERY_KEY = ['attendance', 'override-history'] as const;

export interface CreateOverridePayload {
  student_id: string;
  session_id: string;
  status: 'present' | 'absent';
  reason: string;
}

export interface OverrideHistoryFilters {
  page?: number;
  per_page?: number;
}

export function useOverrideHistory(filters: OverrideHistoryFilters = {}) {
  const params = {
    page: filters.page ?? 1,
    per_page: filters.per_page ?? 20,
    status: 'override',
  };

  return useQuery<PaginatedResponse<AttendanceEvent>>({
    queryKey: [...OVERRIDE_HISTORY_QUERY_KEY, params],
    queryFn: async () => (await api.get(ENDPOINTS.ATTENDANCE.EVENTS, { params })).data,
    select: (raw) => adaptPaginatedAttendanceEvents(raw, 'attendance.override-history'),
    staleTime: 20000,
    refetchOnWindowFocus: false,
  });
}

export function useCreateOverride() {
  const queryClient = useQueryClient();

  return useMutation<void, Error, CreateOverridePayload>({
    mutationFn: async (data) => {
      await api.post(ENDPOINTS.ATTENDANCE.OVERRIDE, data);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: OVERRIDE_HISTORY_QUERY_KEY });
      queryClient.invalidateQueries({ queryKey: ['attendance'] });
      queryClient.invalidateQueries({ queryKey: ['sessions'] });
    },
  });
}
