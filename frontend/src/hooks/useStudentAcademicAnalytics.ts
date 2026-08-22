import { useQuery } from '@tanstack/react-query';
import { loadStudentAcademicDataset } from '@/data/studentAcademicLoader';
import type { StudentAcademicDataset } from '@/types/studentAcademic';

export function useStudentAcademicAnalytics() {
  return useQuery<StudentAcademicDataset>({
    queryKey: ['student-academics', 'xlsx-dataset'],
    queryFn: loadStudentAcademicDataset,
    staleTime: 0,
    refetchOnMount: 'always',
    refetchOnWindowFocus: false,
  });
}
