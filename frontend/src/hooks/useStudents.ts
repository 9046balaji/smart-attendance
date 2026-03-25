import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { uploadFile, api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import { adaptPaginatedStudents, adaptStudentStats } from '@/api/adapters';
import type { PaginatedResponse, Student, StudentStats } from '@/types/api';

export interface StudentFilters {
  page?: number;
  per_page?: number;
  department?: string;
  year?: number;
  section?: string;
  search?: string;
}

export interface EnrollFacePayload {
  studentId: string;
  imageFile: File;
}

export function useStudents(filters: StudentFilters) {
  return useQuery<PaginatedResponse<Student>>({
    queryKey: ['students', filters],
    queryFn: async () => (await api.get(ENDPOINTS.STUDENTS.LIST, { params: filters })).data,
    select: (raw) => adaptPaginatedStudents(raw, 'students.list'),
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });
}

export function useStudentStats() {
  return useQuery<StudentStats>({
    queryKey: ['students', 'stats'],
    queryFn: async () => (await api.get(ENDPOINTS.STUDENTS.STATS)).data,
    select: (raw) => adaptStudentStats(raw, 'students.stats'),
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

export function useEnrollFace() {
  const queryClient = useQueryClient();
  const [uploadProgress, setUploadProgress] = useState<number>(0);

  const mutation = useMutation<void, Error, EnrollFacePayload>({
    mutationFn: async ({ studentId, imageFile }) => {
      const formData = new FormData();
      formData.append('file', imageFile);
      setUploadProgress(0);
      await uploadFile<void>(
        ENDPOINTS.STUDENTS.ENROLL_FACE(studentId),
        formData,
        (percent) => setUploadProgress(percent)
      );
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['students'] });
      setUploadProgress(100);
    },
    onError: () => {
      setUploadProgress(0);
    },
    onSettled: () => {
      setTimeout(() => setUploadProgress(0), 400);
    },
  });

  return {
    ...mutation,
    uploadProgress,
  };
}
