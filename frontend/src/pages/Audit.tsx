import { PageHeader } from '@/components/ui/PageHeader'
import { GlassCard } from '@/components/ui/GlassCard'

export const Audit = () => {
  return (
    <div className="space-y-6">
      <PageHeader title="Audit Log" description="System-wide activity ledger" />
      <GlassCard className="h-64 flex items-center justify-center text-gray-400">
        <p>Audit trail list goes here.</p>
      </GlassCard>
    </div>
  )
}