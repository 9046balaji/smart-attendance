import { PageHeader } from '@/components/ui/PageHeader'
import { SubjectBar } from '@/components/charts/SubjectBar'
import { AttendanceDonut } from '@/components/charts/AttendanceDonut'

export const Summary = () => {
  return (
    <div className="space-y-6">
      <PageHeader 
        title="Reports & Summary" 
        description="Comprehensive attendance analytics" 
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2">
          <SubjectBar />
        </div>
        <div>
          <AttendanceDonut />
        </div>
      </div>
    </div>
  )
}