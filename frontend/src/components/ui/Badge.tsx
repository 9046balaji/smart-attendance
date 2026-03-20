import { cn } from '@/utils/cn'

interface BadgeProps {
  variant:
    | 'present'
    | 'absent'
    | 'late'
    | 'override'
    | 'od_present'
    | 'eligible'
    | 'conditional'
    | 'barred'
    | 'online'
    | 'offline'
    | 'active'
    | 'ended'
    | 'pending'
    | 'approved'
    | 'rejected'
    | string
  label?: string
  size?: 'sm' | 'md'
  pulse?: boolean
}

export default function Badge({ variant, label, size = 'md', pulse = false }: BadgeProps) {
  const sizeClass = size === 'sm' ? 'px-2 py-0.5 text-[11px] font-semibold' : 'px-3 py-1 text-xs font-medium'

  const variantClasses = {
    present: 'bg-success/15 text-success ring-1 ring-success/30',
    absent: 'bg-danger/15 text-danger ring-1 ring-danger/30',
    late: 'bg-warning/15 text-warning ring-1 ring-warning/30',
    override: 'bg-cyan/15 text-cyan ring-1 ring-cyan/30',
    od_present: 'bg-cyan/15 text-cyan ring-1 ring-cyan/30',
    eligible: 'bg-success/15 text-success ring-1 ring-success/30',
    conditional: 'bg-warning/15 text-warning ring-1 ring-warning/30',
    barred: 'bg-danger/15 text-danger ring-1 ring-danger/30',
    online: 'bg-success/15 text-success ring-1 ring-success/30',
    offline: 'bg-danger/15 text-danger ring-1 ring-danger/30',
    active: 'bg-success/15 text-success ring-1 ring-success/30',
    ended: 'bg-white/10 text-muted ring-1 ring-white/20',
    pending: 'bg-warning/15 text-warning ring-1 ring-warning/30',
    approved: 'bg-success/15 text-success ring-1 ring-success/30',
    rejected: 'bg-danger/15 text-danger ring-1 ring-danger/30',
  }

  const variantMap: Record<string, keyof typeof variantClasses> = {
    present: 'present',
    absent: 'absent',
    late: 'late',
    override: 'override',
    'od-present': 'od_present',
    eligible: 'eligible',
    conditional: 'conditional',
    barred: 'barred',
    online: 'online',
    offline: 'offline',
    active: 'active',
    ended: 'ended',
    pending: 'pending',
    approved: 'approved',
    rejected: 'rejected',
  }

  const displayVariant = (variantMap[variant] || variant) as keyof typeof variantClasses
  const classes = variantClasses[displayVariant] || variantClasses.pending

  const texts: Record<string, string> = {
    present: 'Present',
    absent: 'Absent',
    late: 'Late',
    override: 'Override',
    od_present: 'OD Present',
    eligible: 'Eligible',
    conditional: 'Conditional',
    barred: 'Barred',
    online: 'Online',
    offline: 'Offline',
    active: 'Active',
    ended: 'Ended',
    pending: 'Pending',
    approved: 'Approved',
    rejected: 'Rejected',
  }

  return (
    <span className={cn(sizeClass, classes, pulse && 'animate-pulse')}>
      {pulse && (
        <span className="flex h-1.5 w-1.5">
          <span className="animate-ping absolute inline-flex h-1.5 w-1.5 rounded-full bg-current opacity-75" />
          <span className="relative inline-flex rounded-full h-1.5 w-1.5 bg-current" />
        </span>
      )}
      <span>{label || texts[displayVariant] || variant}</span>
    </span>
  )
}

Badge.displayName = 'Badge'