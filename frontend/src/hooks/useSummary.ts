import { useQuery } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import { adaptAttendanceSummaryRows } from '@/api/adapters';
import type { AttendanceSummaryRow } from '@/types/api';

export const useSummary = () => {
  return useQuery<AttendanceSummaryRow[]>({
    queryKey: ['attendance_summary'],
    queryFn: async () => (await api.get(ENDPOINTS.ATTENDANCE.SUMMARY)).data,
    select: (raw) => adaptAttendanceSummaryRows(raw),
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });
};
