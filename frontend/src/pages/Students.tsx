import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { PageHeader } from '@/components/ui/PageHeader'
import { DataTable } from '@/components/ui/DataTable'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { api } from '@/api/client'
import { ENDPOINTS } from '@/api/endpoints'
import { Student } from '@/types/api'

export const Students = () => {
  const { data, isLoading } = useQuery({
    queryKey: ['students'],
    queryFn: async () => {
      const res = await api.get(ENDPOINTS.STUDENTS.BASE)
      return res.data.items as Student[]
    }
  })

  const columns = [
    { header: 'Roll No', accessorKey: 'rollNo' as keyof Student },
    { header: 'Name', accessorKey: 'name' as keyof Student },
    { header: 'Dept', accessorKey: 'department' as keyof Student },
    { header: 'Section', accessorKey: 'section' as keyof Student },
    { header: 'Face Enrolled', cell: (s: Student) => <Badge status={s.faceEnrolled ? 'active' : 'Absent'}>{s.faceEnrolled ? 'Yes' : 'No'}</Badge> },
    { header: 'Action', cell: (s: Student) => <Button variant="ghost" size="sm">Enroll Image</Button> },
  ]

  return (
    <div className="space-y-6">
      <PageHeader 
        title="Students Directory" 
        description="Manage student records and face enrollments" 
        action={<Button>Import Excel</Button>}
      />

      <DataTable data={data || []} columns={columns} isLoading={isLoading} />
    </div>
  )
}