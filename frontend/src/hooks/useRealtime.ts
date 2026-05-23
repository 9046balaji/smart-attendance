import { useQuery } from '@tanstack/react-query'
import { AttendanceEvent, DashboardStats, Device } from '@/types/api'
import { api } from '@/api/client'
import { ENDPOINTS } from '@/api/endpoints'
import { adaptPaginatedAttendanceEvents } from '@/api/adapters'

/**
 * Dashboard stats via React Query — replaces the previous raw useEffect + setInterval
 * implementation that bypassed the query cache and duplicated requests.
 */
export function useRealtimeStats() {
  return useQuery<DashboardStats>({
    queryKey: ['dashboard', 'realtime', 'stats'],
    queryFn: async () => (await api.get(ENDPOINTS.DASHBOARD.STATS)).data,
    refetchInterval: 15_000,
    staleTime: 10_000,
    refetchOnWindowFocus: false,
  })
}

/**
 * Recent attendance events via React Query.
 */
export function useRealtimeEvents() {
  return useQuery<AttendanceEvent[]>({
    queryKey: ['dashboard', 'realtime', 'events'],
    queryFn: async () => (await api.get(ENDPOINTS.ATTENDANCE.EVENTS, { params: { limit: 10 } })).data,
    select: (raw) => {
      const normalized = adaptPaginatedAttendanceEvents(raw, 'dashboard.realtime.events')
      return normalized.items
    },
    refetchInterval: 15_000,
    staleTime: 10_000,
    refetchOnWindowFocus: false,
  })
}

/**
 * Combined hook for backwards compatibility with consumers that
 * previously used `useRealtime()`. Falls back to sensible defaults.
 */
export function useRealtime() {
  const statsQuery = useRealtimeStats()
  const eventsQuery = useRealtimeEvents()

  const stats: DashboardStats = statsQuery.data ?? {
    present_today: 0,
    total_students: 0,
    events_today: 0,
    active_sessions: 0,
    online_devices: 0,
    total_devices: 0,
    offline_alerts: 0,
  }
  const events: AttendanceEvent[] = eventsQuery.data ?? []

  return { events, stats }
}

export function useDeviceStatus(intervalMs = 15000) {
  const devicesQuery = useQuery<Device[]>({
    queryKey: ['devices', 'status'],
    queryFn: async () => (await api.get<Device[]>(ENDPOINTS.DEVICES)).data,
    refetchInterval: intervalMs,
    staleTime: 30000,
    refetchOnWindowFocus: false,
  })

  const devices = devicesQuery.data ?? []
  const onlineCount = devices.filter((d) => d.status === 'online').length
  const offlineCount = devices.filter((d) => d.status !== 'online').length

  return {
    devices,
    onlineCount,
    offlineCount,
    offlineAlerts: offlineCount,
    isLoading: devicesQuery.isLoading,
    error: devicesQuery.error,
    refetch: devicesQuery.refetch,
  }
}