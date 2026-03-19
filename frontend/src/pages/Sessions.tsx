import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { PageHeader } from '@/components/ui/PageHeader'
import { DataTable } from '@/components/ui/DataTable'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Modal } from '@/components/ui/Modal'
import { api } from '@/api/client'
import { ENDPOINTS } from '@/api/endpoints'
import { Session } from '@/types/api'
import { formatDate } from '@/utils/formatters'
import toast from 'react-hot-toast'

export const Sessions = () => {
  const queryClient = useQueryClient()
  const [isOpen, setIsOpen] = useState(false)
  const [roomId, setRoomId] = useState('')
  const [subject, setSubject] = useState('')

  const { data, isLoading } = useQuery({
    queryKey: ['sessions'],
    queryFn: async () => {
      const res = await api.get(ENDPOINTS.SESSIONS.BASE)
      return res.data.items as Session[]
    }
  })

  const createMutation = useMutation({
    mutationFn: async () => {
      return api.post(ENDPOINTS.SESSIONS.BASE, { roomId, subject, section: 'A' })
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['sessions'] })
      setIsOpen(false)
      toast.success('Session started')
    }
  })

  const endMutation = useMutation({
    mutationFn: async (id: string) => {
      return api.patch(ENDPOINTS.SESSIONS.END(id))
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['sessions'] })
      toast.success('Session ended')
    }
  })

  const columns = [
    { header: 'Subject', cell: (s: Session) => <span className="font-medium text-white">{s.subject}</span> },
    { header: 'Room / Section', cell: (s: Session) => <span className="text-gray-400">{s.roomId} ({s.section})</span> },
    { header: 'Started', cell: (s: Session) => <span className="text-gray-400">{formatDate(s.startTime)}</span> },
    { header: 'Students', cell: (s: Session) => <span>{s.attendanceCount} records</span> },
    { header: 'Status', cell: (s: Session) => <Badge status={s.status}>{s.status}</Badge> },
    { header: 'Actions', cell: (s: Session) => s.status === 'active' ? (
      <Button variant="danger" size="sm" onClick={() => endMutation.mutate(s.id)}>End Session</Button>
    ) : null },
  ]

  return (
    <div className="space-y-6">
      <PageHeader 
        title="Class Sessions" 
        description="Manage active teaching sessions" 
        action={<Button onClick={() => setIsOpen(true)}>Start New Session</Button>}
      />

      <DataTable data={data || []} columns={columns} isLoading={isLoading} />

      <Modal isOpen={isOpen} onClose={() => setIsOpen(false)} title="Start New Session">
        <div className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-gray-300 mb-1">Room ID</label>
            <input 
              type="text" 
              value={roomId} 
              onChange={e => setRoomId(e.target.value)}
              className="w-full bg-white/5 border border-white/10 rounded-lg px-4 py-2 text-white" 
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-300 mb-1">Subject</label>
            <input 
              type="text" 
              value={subject} 
              onChange={e => setSubject(e.target.value)}
              className="w-full bg-white/5 border border-white/10 rounded-lg px-4 py-2 text-white" 
            />
          </div>
          <Button className="w-full mt-4" onClick={() => createMutation.mutate()} isLoading={createMutation.isPending}>
            Start Session
          </Button>
        </div>
      </Modal>
    </div>
  )
}