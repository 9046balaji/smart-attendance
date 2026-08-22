import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, downloadFile } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import {
  adaptAttendanceAlerts,
  adaptAttendanceSummaryRows,
  adaptPaginatedAttendanceEvents,
} from '@/api/adapters';
import type { AttendanceAlert, AttendanceEvent, AttendanceSummaryRow, PaginatedResponse } from '@/types/api';
import { track } from '@/utils/telemetry';
import { useAuthStore } from '@/store/authStore';

export interface AttendanceFilters {
  page?: number;
  per_page?: number;
  date?: string;
  department?: string;
  year?: number;
  section?: string;
  status?: string;
  search?: string;
}

export function useAttendanceEvents(filters: AttendanceFilters) {
  return useQuery<PaginatedResponse<AttendanceEvent>>({
    queryKey: ['attendance', 'events', filters],
    queryFn: async () => (await api.get(ENDPOINTS.ATTENDANCE.EVENTS, { params: filters })).data,
    select: (raw) => adaptPaginatedAttendanceEvents(raw),
    refetchInterval: 30000,
    staleTime: 20000,
    refetchOnWindowFocus: false,
  });
}

export function useAttendanceSummary(params: Record<string, unknown>) {
  const { hasHydrated } = useAuthStore();
  return useQuery<AttendanceSummaryRow[]>({
    queryKey: ['attendance', 'summary', params],
    queryFn: async () => (await api.get(ENDPOINTS.ATTENDANCE.SUMMARY, { params })).data,
    select: (raw) => adaptAttendanceSummaryRows(raw),
    enabled: hasHydrated,
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });
}

export function useAttendanceAlerts(params: Record<string, unknown>) {
  return useQuery<AttendanceAlert[]>({
    queryKey: ['attendance', 'alerts', params],
    queryFn: async () => (await api.get(ENDPOINTS.ATTENDANCE.ALERTS, { params })).data,
    select: (raw) => adaptAttendanceAlerts(raw),
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });
}

export function useOverrideAttendance() {
  const queryClient = useQueryClient();
  return useMutation<void, Error, { student_id: string; session_id: string; status: string; reason: string }>({
    mutationFn: async (data) => {
      await api.post(ENDPOINTS.ATTENDANCE.OVERRIDE, data);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['attendance'] });
      queryClient.invalidateQueries({ queryKey: ['sessions'] });
    },
  });
}

export function useExportReport() {
  return (
    params: Record<string, unknown>,
    filename: string,
    meta?: { page?: string; format?: string }
  ) => {
    const extension = filename.includes('.') ? filename.split('.').pop()?.toLowerCase() : undefined;
    track('export.clicked', {
      page: meta?.page ?? 'attendance',
      format: meta?.format ?? extension ?? 'unknown',
    });
    return downloadFile(ENDPOINTS.ATTENDANCE.REPORT_EXPORT, filename, params);
  };
}
