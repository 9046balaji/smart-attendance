import { PageHeader } from '@/components/ui/PageHeader'
import { GlassCard } from '@/components/ui/GlassCard'
import { Button } from '@/components/ui/Button'

export const Timetable = () => {
  return (
    <div className="space-y-6">
      <PageHeader 
        title="Class Timetable" 
        description="Manage schedules and automatic session generation" 
        action={<Button>Import Timetable</Button>}
      />

      <GlassCard className="h-96 flex items-center justify-center">
        <p className="text-gray-400">Timetable grid view will be loaded here based on department and section selection.</p>
      </GlassCard>
    </div>
  )
}