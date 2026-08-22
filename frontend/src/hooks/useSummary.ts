import { useQuery } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import { adaptAttendanceSummaryRows } from '@/api/adapters';
import type { AttendanceSummaryRow } from '@/types/api';
import { useAuthStore } from '@/store/authStore';

export const useSummary = () => {
  const { hasHydrated } = useAuthStore();
  return useQuery<AttendanceSummaryRow[]>({
    queryKey: ['attendance_summary'],
    queryFn: async () => (await api.get(ENDPOINTS.ATTENDANCE.SUMMARY)).data,
    select: (raw) => adaptAttendanceSummaryRows(raw),
    enabled: hasHydrated,
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });
};
