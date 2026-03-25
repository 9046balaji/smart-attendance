import { useQuery } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import type { Device } from '@/types/api';

export function useDevices() {
  const query = useQuery<Device[]>({
    queryKey: ['devices', 'polling'],
    queryFn: async () => (await api.get<Device[]>(ENDPOINTS.DEVICES)).data,
    refetchInterval: 15000,
    refetchIntervalInBackground: false,
    staleTime: 10000,
    refetchOnWindowFocus: false,
  });

  return {
    devices: query.data ?? [],
    isLoading: query.isLoading,
    isError: query.isError,
    refetch: query.refetch,
  };
}
