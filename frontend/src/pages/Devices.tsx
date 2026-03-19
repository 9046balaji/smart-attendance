import { useQuery } from '@tanstack/react-query'
import { PageHeader } from '@/components/ui/PageHeader'
import { MetricCard } from '@/components/ui/MetricCard'
import { api } from '@/api/client'
import { ENDPOINTS } from '@/api/endpoints'
import { Device } from '@/types/api'
import { Cpu } from 'lucide-react'

export const Devices = () => {
  const { data } = useQuery({
    queryKey: ['devices'],
    queryFn: async () => {
      const res = await api.get(ENDPOINTS.DEVICES)
      return res.data.items as Device[]
    },
    refetchInterval: 30000
  })

  return (
    <div className="space-y-6">
      <PageHeader title="Edge Devices" description="Monitor physical camera node status" />
      
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        {(data || []).map(device => (
          <MetricCard 
            key={device.id}
            title={device.roomName} 
            value={device.status.toUpperCase()} 
            icon={<Cpu />} 
            color={device.status === 'online' ? 'green' : 'red'} 
            trend={`Seen: ${device.lastSeen.split('T')[1]?.split('.')[0] || '-'}`}
          />
        ))}
      </div>
    </div>
  )
}