import { useQuery } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';

export const useTimetable = (branch: string, year: string, section: string) => {
  return useQuery({
    queryKey: ['timetable', branch, year, section],
    queryFn: async () => {
      try {
        const { data } = await api.get(ENDPOINTS.TIMETABLE.BASE, {
          params: { branch, year, section }
        });
        return data;
      } catch (err) {
        console.warn('API /timetable failed. Returning structured mock.');
        return {
          'Mon': [{ hour: '09:00', name: 'Machine Learning', type: 'L', duration: 1 }, { hour: '10:00', name: 'Cloud Computing', type: 'L', duration: 1 }, { hour: '14:00', name: 'AI Lab', type: 'P', duration: 2 }],
          'Tue': [{ hour: '09:00', name: 'Web Dev', type: 'L', duration: 1 }, { hour: '13:00', name: 'Robotics', type: 'T', duration: 1 }],
        };
      }
    },
    staleTime: 300000, // 5 min
  });
};
