import { useQuery } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';

export const useSummary = () => {
  return useQuery({
    queryKey: ['attendance_summary'],
    queryFn: async () => (await api.get(ENDPOINTS.ATTENDANCE.SUMMARY)).data,
  });
};
