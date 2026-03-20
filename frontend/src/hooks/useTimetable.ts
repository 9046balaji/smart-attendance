import { useQuery } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';

export const useTimetable = (branch: string, year: string, section: string) => {
  return useQuery({
    queryKey: ['timetable', branch, year, section],
    queryFn: async () =>
      (await api.get(ENDPOINTS.TIMETABLE.BASE, {
        params: { branch, year, section },
      })).data,
    staleTime: 300000, // 5 min
  });
};
