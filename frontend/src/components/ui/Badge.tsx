import { cn } from '@/utils/cn';
import { Check, ShieldCheck, AlertTriangle } from 'lucide-react';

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
    | 'face_verified'
    | 'risk_high'
    | 'risk_medium'
    | 'risk_low'
    | string;
  label?: string;
  size?: 'sm' | 'md';
  pulse?: boolean;
  showIcon?: boolean;
}

export default function Badge({ variant, label, size = 'md', pulse = false, showIcon = true }: BadgeProps) {
  const sizeClass = size === 'sm' ? 'px-2 py-0.5 text-[11px] font-semibold rounded-md' : 'px-3 py-1 text-xs font-semibold rounded-lg';

  const variantClasses = {
    present: 'bg-emerald-50 dark:bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 border border-emerald-300 dark:border-emerald-500/30',
    absent: 'bg-rose-50 dark:bg-rose-500/15 text-rose-700 dark:text-rose-400 border border-rose-300 dark:border-rose-500/30',
    late: 'bg-amber-50 dark:bg-amber-500/15 text-amber-700 dark:text-amber-400 border border-amber-300 dark:border-amber-500/30',
    override: 'bg-cyan-50 dark:bg-cyan-500/15 text-cyan-700 dark:text-cyan-400 border border-cyan-300 dark:border-cyan-500/30',
    od_present: 'bg-cyan-50 dark:bg-cyan-500/15 text-cyan-700 dark:text-cyan-400 border border-cyan-300 dark:border-cyan-500/30',
    eligible: 'bg-emerald-50 dark:bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 border border-emerald-300 dark:border-emerald-500/30',
    conditional: 'bg-amber-50 dark:bg-amber-500/15 text-amber-700 dark:text-amber-400 border border-amber-300 dark:border-amber-500/30',
    barred: 'bg-rose-50 dark:bg-rose-500/15 text-rose-700 dark:text-rose-400 border border-rose-300 dark:border-rose-500/30',
    online: 'bg-emerald-50 dark:bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 border border-emerald-300 dark:border-emerald-500/30',
    offline: 'bg-rose-50 dark:bg-rose-500/15 text-rose-700 dark:text-rose-400 border border-rose-300 dark:border-rose-500/30',
    active: 'bg-emerald-50 dark:bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 border border-emerald-300 dark:border-emerald-500/30',
    ended: 'bg-slate-100 dark:bg-white/10 text-slate-700 dark:text-slate-400 border border-slate-300 dark:border-white/20',
    pending: 'bg-amber-50 dark:bg-amber-500/15 text-amber-700 dark:text-amber-400 border border-amber-300 dark:border-amber-500/30',
    approved: 'bg-emerald-50 dark:bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 border border-emerald-300 dark:border-emerald-500/30',
    rejected: 'bg-rose-50 dark:bg-rose-500/15 text-rose-700 dark:text-rose-400 border border-rose-300 dark:border-rose-500/30',
    face_verified: 'bg-cyan-50 dark:bg-cyan-500/15 text-cyan-700 dark:text-cyan-400 border border-cyan-300 dark:border-cyan-500/40 shadow-xs shadow-cyan-500/10',
    risk_high: 'bg-rose-50 dark:bg-rose-500/20 text-rose-700 dark:text-rose-400 border border-rose-300 dark:border-rose-500/40 animate-pulse',
    risk_medium: 'bg-amber-50 dark:bg-amber-500/20 text-amber-700 dark:text-amber-300 border border-amber-300 dark:border-amber-500/40',
    risk_low: 'bg-emerald-50 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-400 border border-emerald-300 dark:border-emerald-500/40',
  };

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
    face_verified: 'face_verified',
    'face-verified': 'face_verified',
    risk_high: 'risk_high',
    risk_medium: 'risk_medium',
    risk_low: 'risk_low',
  };

  const displayVariant = (variantMap[variant] || variant) as keyof typeof variantClasses;
  const classes = variantClasses[displayVariant] || variantClasses.pending;

  const texts: Record<string, string> = {
    present: 'Present',
    absent: 'Absent',
    late: 'Late',
    override: 'Override',
    od_present: 'OD Present',
    eligible: 'Eligible (≥75%)',
    conditional: 'Condonation (65-74%)',
    barred: 'Detained (<65%)',
    online: 'Online',
    offline: 'Offline',
    active: 'Active',
    ended: 'Ended',
    pending: 'Pending',
    approved: 'Approved',
    rejected: 'Rejected',
    face_verified: 'Face Verified ✓',
    risk_high: 'High Risk (<65%)',
    risk_medium: 'Warning (65-74%)',
    risk_low: 'Good (≥75%)',
  };

  return (
    <span className={cn('inline-flex items-center gap-1 font-sora tracking-wide shrink-0', sizeClass, classes, pulse && 'animate-pulse')}>
      {displayVariant === 'face_verified' && showIcon && (
        <ShieldCheck className="w-3.5 h-3.5 text-[#00D4FF] shrink-0" />
      )}
      {displayVariant === 'present' && showIcon && (
        <Check className="w-3 h-3 text-[#00E896] shrink-0" />
      )}
      {displayVariant === 'risk_high' && showIcon && (
        <AlertTriangle className="w-3 h-3 text-[#FF6B6B] shrink-0" />
      )}
      <span>{label || texts[displayVariant] || variant}</span>
    </span>
  );
}

Badge.displayName = 'Badge';