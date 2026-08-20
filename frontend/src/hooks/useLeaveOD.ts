import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, uploadFile } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import type { CondonationRequest, Holiday, ODRequest, PaginatedResponse } from '@/types/api';

export function useODRequests(params: Record<string, unknown>) {
  return useQuery<PaginatedResponse<ODRequest>>({
    queryKey: ['od', 'requests', params],
    queryFn: async () => {
      const res = await api.get(ENDPOINTS.LEAVE_OD.OD_LIST, { params });
      const raw = res.data;
      if (Array.isArray(raw)) {
        return {
          items: raw as ODRequest[],
          total: raw.length,
          page: 1,
          page_size: Math.max(raw.length, 10),
          total_pages: 1,
        };
      }
      return raw as PaginatedResponse<ODRequest>;
    },
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });
}

export function useCreateODRequest() {
  const queryClient = useQueryClient();
  return useMutation<ODRequest, Error, FormData>({
    mutationFn: (data) => uploadFile<ODRequest>(ENDPOINTS.LEAVE_OD.OD_CREATE, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['od'] });
    },
  });
}

export function useCreateStudentODRequest() {
  const queryClient = useQueryClient();
  return useMutation<ODRequest, Error, { eventName: string; eventDate: string; duration: string; reason: string }>({
    mutationFn: async (data) => {
      const payload = {
        event_name: data.eventName,
        event_date: data.eventDate,
        duration_days: parseInt(data.duration, 10),
        reason: data.reason
      };
      return (await api.post<ODRequest>(ENDPOINTS.STUDENT_PORTAL.OD_CREATE, payload)).data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['student_od'] });
    },
  });
}

export function useReviewODRequest() {
  const queryClient = useQueryClient();
  return useMutation<ODRequest, Error, { id: number; status: 'faculty_approved' | 'hod_approved' | 'rejected'; rejection_reason?: string }>({
    mutationFn: async ({ id, ...data }) => (await api.patch<ODRequest>(ENDPOINTS.LEAVE_OD.OD_REVIEW(id), data)).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['od'] });
    },
  });
}

export function useCondonationRequests(params: Record<string, unknown>) {
  return useQuery<PaginatedResponse<CondonationRequest>>({
    queryKey: ['condonation', params],
    queryFn: async () => {
      const res = await api.get(ENDPOINTS.LEAVE_OD.CONDONATION_LIST, { params });
      const raw = res.data;
      if (Array.isArray(raw)) {
        return {
          items: raw as CondonationRequest[],
          total: raw.length,
          page: 1,
          page_size: Math.max(raw.length, 10),
          total_pages: 1,
        };
      }
      return raw as PaginatedResponse<CondonationRequest>;
    },
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });
}

export function useReviewCondonation() {
  const queryClient = useQueryClient();
  return useMutation<CondonationRequest, Error, { id: number; hod_decision: 'approved' | 'rejected'; rejection_reason?: string }>({
    mutationFn: async ({ id, ...data }) =>
      (await api.patch<CondonationRequest>(ENDPOINTS.LEAVE_OD.CONDONATION_REVIEW(id), data)).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['condonation'] });
    },
  });
}

export function useHolidays() {
  return useQuery<Holiday[]>({
    queryKey: ['holidays'],
    queryFn: async () => (await api.get<Holiday[]>(ENDPOINTS.LEAVE_OD.HOLIDAYS)).data,
    staleTime: 60 * 60 * 1000,
    refetchOnWindowFocus: false,
  });
}
