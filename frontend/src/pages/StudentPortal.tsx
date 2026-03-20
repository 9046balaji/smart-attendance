import PageHeader from '@/components/ui/PageHeader'
import GlassCard from '@/components/ui/GlassCard'

export default function StudentPortal() {
  return (
    <div className="space-y-6">
      <PageHeader 
        title="Student Portal" 
        subtitle="View your attendance and requests"
      />
      <GlassCard>
        <p className="text-muted">Student self-service portal - coming soon</p>
      </GlassCard>
    </div>
  )
}
