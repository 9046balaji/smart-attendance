import { useEffect } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { AttendanceEvent, DashboardStats, Device } from '@/types/api'
import { api } from '@/api/client'
import { ENDPOINTS } from '@/api/endpoints'
import { adaptPaginatedAttendanceEvents } from '@/api/adapters'

export function useRealtimeStats() {
  return useQuery<DashboardStats>({
    queryKey: ['dashboard', 'realtime', 'stats'],
    queryFn: async () => (await api.get(ENDPOINTS.DASHBOARD.STATS)).data,
    refetchInterval: 15_000,
    staleTime: 10_000,
    refetchOnWindowFocus: false,
  })
}

export function useRealtimeEvents() {
  return useQuery<AttendanceEvent[]>({
    queryKey: ['dashboard', 'realtime', 'events'],
    queryFn: async () => (await api.get(ENDPOINTS.ATTENDANCE.EVENTS, { params: { limit: 10 } })).data,
    select: (raw) => {
      const normalized = adaptPaginatedAttendanceEvents(raw)
      return normalized.items
    },
    refetchInterval: 15_000,
    staleTime: 10_000,
    refetchOnWindowFocus: false,
  })
}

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

export function useWebSocketStream(onEventReceived?: (event: AttendanceEvent) => void) {
  const queryClient = useQueryClient()

  useEffect(() => {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const wsUrl = `${protocol}//${window.location.host}${ENDPOINTS.ATTENDANCE.WS_ATTENDANCE}`

    let ws: WebSocket | null = null
    let reconnectTimer: NodeJS.Timeout | null = null

    function connect() {
      try {
        ws = new WebSocket(wsUrl)

        ws.onmessage = (event) => {
          try {
            const data = JSON.parse(event.data)
            if (data.type === 'ATTENDANCE_EVENT' && data.event) {
              queryClient.invalidateQueries({ queryKey: ['dashboard', 'realtime'] })
              queryClient.invalidateQueries({ queryKey: ['attendance'] })
              onEventReceived?.(data.event)
            }
          } catch {
            // Ignore heartbeat or non-JSON payloads
          }
        }

        ws.onclose = () => {
          reconnectTimer = setTimeout(connect, 5000)
        }

        ws.onerror = () => {
          ws?.close()
        }
      } catch {
        reconnectTimer = setTimeout(connect, 10000)
      }
    }

    connect()

    return () => {
      if (reconnectTimer) clearTimeout(reconnectTimer)
      if (ws) ws.close()
    }
  }, [queryClient, onEventReceived])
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