import { useQuery } from '@tanstack/react-query';
import { ENDPOINTS } from '@/api/endpoints';

const HEALTH_CHECK_INTERVAL_MS = 30_000;
const HEALTH_CHECK_TIMEOUT_MS = 8_000;

export const API_HEALTH_QUERY_KEY = ['system', 'api-health'] as const;

const getApiBaseUrl = (): string => import.meta.env.VITE_API_URL ?? 'http://localhost:8000';

const buildHealthUrls = (): string[] => {
  const baseUrl = getApiBaseUrl();

  return [
    new URL('/health', baseUrl).toString(),
    baseUrl,
    new URL(ENDPOINTS.HEALTH, baseUrl).toString(),
  ];
};

async function fetchWithTimeout(url: string, signal: AbortSignal): Promise<Response> {
  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), HEALTH_CHECK_TIMEOUT_MS);

  const abortHandler = () => controller.abort();
  signal.addEventListener('abort', abortHandler);

  try {
    return await fetch(url, {
      method: 'GET',
      cache: 'no-store',
      credentials: 'omit',
      signal: controller.signal,
      headers: {
        Accept: 'application/json',
      },
    });
  } finally {
    window.clearTimeout(timeoutId);
    signal.removeEventListener('abort', abortHandler);
  }
}

export interface ApiHealthState {
  isHealthy: boolean;
  isChecking: boolean;
  lastChecked: Date | null;
  retryCheck: () => Promise<boolean>;
}

export function useApiHealth(): ApiHealthState {
  const query = useQuery<boolean>({
    queryKey: API_HEALTH_QUERY_KEY,
    queryFn: async ({ signal }) => {
      const urls = buildHealthUrls();

      for (const url of urls) {
        try {
          const response = await fetchWithTimeout(url, signal);
          if (response.ok) {
            return true;
          }
        } catch {
          // Try the next fallback URL.
        }
      }

      return false;
    },
    refetchInterval: HEALTH_CHECK_INTERVAL_MS,
    refetchIntervalInBackground: true,
    retry: false,
    staleTime: 0,
  });

  const lastCheckedAt = query.dataUpdatedAt;

  return {
    isHealthy: query.data ?? true,
    isChecking: query.isFetching,
    lastChecked: lastCheckedAt > 0 ? new Date(lastCheckedAt) : null,
    retryCheck: async () => {
      const result = await query.refetch();
      return result.data ?? false;
    },
  };
}
