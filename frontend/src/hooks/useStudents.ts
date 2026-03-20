import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { uploadFile, api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import type { PaginatedResponse, Student, StudentStats } from '@/types/api';

export interface StudentFilters {
  page?: number;
  per_page?: number;
  department?: string;
  year?: number;
  section?: string;
  search?: string;
}

export function useStudents(filters: StudentFilters) {
  return useQuery<PaginatedResponse<Student>>({
    queryKey: ['students', filters],
    queryFn: async () =>
      (await api.get<PaginatedResponse<Student>>(ENDPOINTS.STUDENTS.LIST, { params: filters })).data,
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });
}

export function useStudentStats() {
  return useQuery<StudentStats>({
    queryKey: ['students', 'stats'],
    queryFn: async () => (await api.get<StudentStats>(ENDPOINTS.STUDENTS.STATS)).data,
    staleTime: 60000,
    refetchOnWindowFocus: false,
  });
}

export function useImportStudents() {
  const queryClient = useQueryClient();
  return useMutation<{ imported: number; skipped: number; errors: string[] }, Error, FormData>({
    mutationFn: (formData) => uploadFile(ENDPOINTS.STUDENTS.IMPORT, formData),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['students'] });
    },
  });
}

export function useEnrollFace(studentId: string) {
  const queryClient = useQueryClient();
  return useMutation<void, Error, FormData>({
    mutationFn: (formData) => uploadFile<void>(ENDPOINTS.STUDENTS.ENROLL_FACE(studentId), formData),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['students'] });
    },
  });
}
