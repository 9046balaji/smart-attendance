import { useQuery } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import { AuditLog } from '@/types/api';

export const useAudit = (searchTerm: string) => {
  return useQuery<AuditLog[]>({
    queryKey: ['audit', searchTerm],
    queryFn: async () =>
      (await api.get<AuditLog[]>(ENDPOINTS.AUDIT, { params: { search: searchTerm } })).data,
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });
};
