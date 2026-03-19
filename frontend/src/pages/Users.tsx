import { PageHeader } from '@/components/ui/PageHeader'
import { GlassCard } from '@/components/ui/GlassCard'

export const Users = () => {
  return (
    <div className="space-y-6">
      <PageHeader title="User Management" description="Superadmin access only" />
      <GlassCard className="h-64 flex items-center justify-center text-gray-400">
        <p>User administration interface goes here.</p>
      </GlassCard>
    </div>
  )
}