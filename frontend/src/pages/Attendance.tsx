import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { PageHeader } from '@/components/ui/PageHeader'
import { DataTable } from '@/components/ui/DataTable'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { api } from '@/api/client'
import { ENDPOINTS } from '@/api/endpoints'
import { AttendanceEvent } from '@/types/api'
import { formatDate } from '@/utils/formatters'
import { Download, Search } from 'lucide-react'

export const Attendance = () => {
  const [search, setSearch] = useState('')
  
  const { data, isLoading } = useQuery({
    queryKey: ['attendance', search],
    queryFn: async () => {
      const res = await api.get(ENDPOINTS.ATTENDANCE.EVENTS, { params: { search } })
      return res.data.items as AttendanceEvent[]
    }
  })

  const handleExport = async () => {
    try {
      const res = await api.get(ENDPOINTS.ATTENDANCE.EXPORT, { responseType: 'blob' })
      const url = window.URL.createObjectURL(new Blob([res.data]))
      const link = document.createElement('a')
      link.href = url
      link.setAttribute('download', 'attendance_report.xlsx')
      document.body.appendChild(link)
      link.click()
    } catch (err) {
      console.error('Export failed', err)
    }
  }

  const columns = [
    { header: 'Time', cell: (e: AttendanceEvent) => <span className="text-gray-400">{formatDate(e.timestamp)}</span> },
    { header: 'Student', cell: (e: AttendanceEvent) => (
      <div>
        <div className="font-medium text-white">{e.studentName}</div>
        <div className="text-xs text-gray-500">{e.rollNo}</div>
      </div>
    ) },
    { header: 'Room', accessorKey: 'roomId' as keyof AttendanceEvent },
    { header: 'Confidence', cell: (e: AttendanceEvent) => <span className="text-accent-cyan">{e.confidence}%</span> },
    { header: 'Status', cell: (e: AttendanceEvent) => <Badge status={e.status}>{e.status}</Badge> },
    { header: 'Source', cell: (e: AttendanceEvent) => <span className="text-gray-400 capitalize">{e.source}</span> },
  ]

  return (
    <div className="space-y-6">
      <PageHeader 
        title="Live Attendance Feed" 
        description="Filter and monitor real-time attendance logs" 
        action={
          <Button variant="secondary" onClick={handleExport}>
            <Download size={16} className="mr-2" /> Export XLSX
          </Button>
        }
      />

      <div className="flex gap-4 mb-6">
        <div className="relative flex-1 max-w-sm">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" size={18} />
          <input 
            type="text"
            placeholder="Search student or roll no..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full bg-white/5 border border-white/10 rounded-lg pl-10 pr-4 py-2 text-white placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-accent-cyan"
          />
        </div>
      </div>

      <DataTable data={data || []} columns={columns} isLoading={isLoading} />
    </div>
  )
}