import { useState } from 'react'
import { PageHeader } from '@/components/ui/PageHeader'
import { GlassCard } from '@/components/ui/GlassCard'
import { Button } from '@/components/ui/Button'
import { api } from '@/api/client'
import { ENDPOINTS } from '@/api/endpoints'
import toast from 'react-hot-toast'
import { useMutation } from '@tanstack/react-query'

export const Override = () => {
  const [studentId, setStudentId] = useState('')
  const [sessionId, setSessionId] = useState('')
  const [status, setStatus] = useState('Present')
  const [reason, setReason] = useState('')

  const mutate = useMutation({
    mutationFn: async () => {
      return api.post(ENDPOINTS.ATTENDANCE.OVERRIDE, { studentId, sessionId, status, reason })
    },
    onSuccess: () => {
      toast.success('Attendance overridden successfully')
      setStudentId('')
      setReason('')
    },
    onError: () => {
      toast.error('Failed to override attendance')
    }
  })

  return (
    <div className="space-y-6 max-w-2xl mx-auto">
      <PageHeader title="Manual Override" description="Manually adjust student attendance records" />
      
      <GlassCard>
        <form onSubmit={(e) => { e.preventDefault(); mutate.mutate(); }} className="space-y-5">
          <div>
            <label className="block text-sm font-medium text-gray-300 mb-1">Student Roll No</label>
            <input type="text" required value={studentId} onChange={e=>setStudentId(e.target.value)} className="w-full bg-white/5 border border-white/10 rounded-lg px-4 py-2 text-white" />
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-300 mb-1">Session ID</label>
            <input type="text" required value={sessionId} onChange={e=>setSessionId(e.target.value)} className="w-full bg-white/5 border border-white/10 rounded-lg px-4 py-2 text-white" />
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-300 mb-1">New Status</label>
            <select value={status} onChange={e=>setStatus(e.target.value)} className="w-full bg-[#0a0f1e] border border-white/10 rounded-lg px-4 py-2 text-white">
              <option value="Present">Present</option>
              <option value="Absent">Absent</option>
              <option value="Late">Late</option>
            </select>
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-300 mb-1">Reason (Required for audit log)</label>
            <input type="text" required value={reason} onChange={e=>setReason(e.target.value)} className="w-full bg-white/5 border border-white/10 rounded-lg px-4 py-2 text-white" />
          </div>
          <Button type="submit" className="w-full" isLoading={mutate.isPending}>Submit Override</Button>
        </form>
      </GlassCard>
    </div>
  )
}