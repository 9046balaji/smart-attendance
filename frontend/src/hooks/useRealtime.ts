import { useState, useEffect } from 'react'
import { useQuery } from '@tanstack/react-query'
import { AttendanceEvent, DashboardStats, Device } from '@/types/api'
import { api } from '@/api/client'
import { ENDPOINTS } from '@/api/endpoints'
import { adaptPaginatedAttendanceEvents } from '@/api/adapters'

export function useRealtime() {
  const [events, setEvents] = useState<AttendanceEvent[]>([])
  const [stats, setStats] = useState<DashboardStats>({
    present_today: 0,
    total_students: 0,
    events_today: 0,
    active_sessions: 0,
    online_devices: 0,
    total_devices: 0,
    offline_alerts: 0
  })

  useEffect(() => {
    const fetchData = async () => {
      try {
        const [statsRes, eventsRes] = await Promise.all([
          api.get(ENDPOINTS.DASHBOARD.STATS),
          api.get(ENDPOINTS.ATTENDANCE.EVENTS, { params: { limit: 10 } })
        ])
        if (statsRes.data) setStats(statsRes.data)
        if (eventsRes.data) {
          const normalized = adaptPaginatedAttendanceEvents(eventsRes.data, 'dashboard.realtime.events')
          setEvents(normalized.items)
        }
      } catch (err) {
        console.error('Failed to fetch realtime data', err)
      }
    }

    fetchData()
    const interval = setInterval(fetchData, 15000)
    return () => clearInterval(interval)
  }, [])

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