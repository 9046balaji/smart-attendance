import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import type { ReviewCycle } from '@/types/api';
import { useAuthStore } from '@/store/authStore';

export interface ComplianceStatus {
  student_id: string;
  student_name: string;
  section: string;
  subject_code: string;
  subject_name: string;
  session_type: 'L' | 'T' | 'P';
  attended: number;
  total: number;
  percentage: number;
  eligibility: 'eligible' | 'conditional' | 'barred';
  weeks_remaining: number;
  projected_percentage: number;
}

export function useReviewCycles(params: Record<string, unknown>) {
  const { hasHydrated } = useAuthStore();
  return useQuery<ReviewCycle[]>({
    queryKey: ['compliance', 'cycles', params],
    queryFn: async () => (await api.get<ReviewCycle[]>(ENDPOINTS.COMPLIANCE.REVIEW_CYCLES, { params })).data,
    enabled: hasHydrated,
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });
}

export function useRunReview() {
  const queryClient = useQueryClient();
  return useMutation<ReviewCycle, Error, Record<string, unknown>>({
    mutationFn: async (data) => (await api.post<ReviewCycle>(ENDPOINTS.COMPLIANCE.RUN_REVIEW, data)).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['compliance'] });
    },
  });
}

export function useDefaulterList(params: Record<string, unknown>) {
  return useQuery<ComplianceStatus[]>({
    queryKey: ['compliance', 'defaulters', params],
    queryFn: async () => (await api.get<ComplianceStatus[]>(ENDPOINTS.COMPLIANCE.DEFAULTER_LIST, { params })).data,
    enabled: Object.keys(params).length > 0,
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });
}

export function useEligibility(params: Record<string, unknown>) {
  return useQuery<ComplianceStatus[]>({
    queryKey: ['compliance', 'eligibility', params],
    queryFn: async () => (await api.get<ComplianceStatus[]>(ENDPOINTS.COMPLIANCE.ELIGIBILITY, { params })).data,
    enabled: Object.keys(params).length > 0,
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });
}
