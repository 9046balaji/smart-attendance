import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { uploadFile, api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import { adaptPaginatedStudents, adaptStudentStats } from '@/api/adapters';
import type { PaginatedResponse, Student, StudentStats } from '@/types/api';
import { useAuthStore } from '@/store/authStore';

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

/**
 * `viewer` is an audit/accreditation role and must not receive student rows:
 * they carry name, phone, email and guardian contact. `canViewStudentRows`
 * already states this, and `useViewerPIIFilter` masks the fields — but masking
 * in the browser is not a control, because the PII has already crossed the
 * wire. The backend correctly refuses this endpoint for viewer, so the fix is
 * to stop asking rather than to widen the API.
 *
 * Skipping the request also removes the 403 that made every viewer page look
 * like it had failed to load.
 */
function canRequestStudentRows(role: string | null | undefined): boolean {
  return role !== 'viewer';
}

export function useStudents(filters: StudentFilters) {
  const { hasHydrated, role, user } = useAuthStore();
  const effectiveRole = user?.role ?? role;
  const cleanParams: Record<string, unknown> = {};
  if (filters.page) cleanParams.page = filters.page;
  if (filters.per_page) cleanParams.per_page = filters.per_page;
  if (filters.department) cleanParams.department = filters.department;
  if (filters.year && filters.year > 0) cleanParams.year = filters.year;
  if (filters.section) cleanParams.section = filters.section;
  if (filters.search) cleanParams.search = filters.search;

  return useQuery<PaginatedResponse<Student>>({
    queryKey: ['students', cleanParams],
    queryFn: async () => (await api.get(ENDPOINTS.STUDENTS.LIST, { params: cleanParams })).data,
    select: (raw) => adaptPaginatedStudents(raw),
    enabled: hasHydrated && canRequestStudentRows(effectiveRole),
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });
}

export function useStudentStats() {
  const { hasHydrated } = useAuthStore();
  return useQuery<StudentStats>({
    queryKey: ['students', 'stats'],
    queryFn: async () => (await api.get(ENDPOINTS.STUDENTS.STATS)).data,
    select: (raw) => adaptStudentStats(raw),
    enabled: hasHydrated,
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
