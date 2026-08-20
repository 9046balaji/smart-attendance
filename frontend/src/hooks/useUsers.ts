import { useQuery } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import { adaptUsers } from '@/api/adapters';
import type { User } from '@/types/api';

export const useUsers = () => {
  return useQuery<User[]>({
    queryKey: ['users'],
    queryFn: async () => (await api.get(ENDPOINTS.AUTH.USERS)).data,
    select: (raw) => adaptUsers(raw),
    staleTime: 60000,
    refetchOnWindowFocus: false,
  });
};
