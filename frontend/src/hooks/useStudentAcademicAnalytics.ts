import { useQuery } from '@tanstack/react-query';
import { loadStudentAcademicDataset } from '@/data/studentAcademicLoader';
import type { StudentAcademicDataset } from '@/types/studentAcademic';

export function useStudentAcademicAnalytics() {
  return useQuery<StudentAcademicDataset>({
    queryKey: ['student-academics', 'xlsx-dataset'],
    queryFn: loadStudentAcademicDataset,
    // Cache the XLSX dataset for 5 minutes — parsing is expensive and the
    // data doesn't change between SPA navigations.
    staleTime: 5 * 60 * 1000,
    gcTime: 10 * 60 * 1000,
    refetchOnMount: false,
    refetchOnWindowFocus: false,
  });
}
