import { useState, useEffect } from 'react'
import { AttendanceEvent, DashboardStats } from '@/types/api'
import { api } from '@/api/client'
import { ENDPOINTS } from '@/api/endpoints'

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
        if (eventsRes.data?.items) setEvents(eventsRes.data.items)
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