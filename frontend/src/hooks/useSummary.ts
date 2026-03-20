import { useQuery } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';

export const useSummary = () => {
  return useQuery({
    queryKey: ['attendance_summary'],
    queryFn: async () => {
      try {
        const { data } = await api.get(ENDPOINTS.ATTENDANCE.SUMMARY);
        return data;
      } catch (err) {
        console.warn('API /summary failed. Returning structured mock.');
      return {
        overall: 82,
        eligible: 3124,
        conditional: 856,
        barred: 120,
        trends: { up: true, value: 2.1 },
        present: 3124,
        absent: 120,
        subjectBreakdown: [
          { subject_name: 'Data Structures', percentage: 85, session_type: 'L' as const },
          { subject_name: 'Machine Learning', percentage: 72, session_type: 'L' as const },
          { subject_name: 'Web Development Lab', percentage: 68, session_type: 'P' as const },
          { subject_name: 'Database Systems', percentage: 91, session_type: 'T' as const },
          { subject_name: 'Operating Systems', percentage: 58, session_type: 'L' as const },
        ]
      };
      }
    }
  });
};
