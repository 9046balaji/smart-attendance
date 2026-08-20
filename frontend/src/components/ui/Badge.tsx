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
    present: 'bg-[#00E896]/15 text-[#00E896] border border-[#00E896]/30',
    absent: 'bg-[#FF6B6B]/15 text-[#FF6B6B] border border-[#FF6B6B]/30',
    late: 'bg-amber-500/15 text-amber-400 border border-amber-500/30',
    override: 'bg-[#00D4FF]/15 text-[#00D4FF] border border-[#00D4FF]/30',
    od_present: 'bg-[#00D4FF]/15 text-[#00D4FF] border border-[#00D4FF]/30',
    eligible: 'bg-[#00E896]/15 text-[#00E896] border border-[#00E896]/30',
    conditional: 'bg-amber-500/15 text-amber-400 border border-amber-500/30',
    barred: 'bg-[#FF6B6B]/15 text-[#FF6B6B] border border-[#FF6B6B]/30',
    online: 'bg-[#00E896]/15 text-[#00E896] border border-[#00E896]/30',
    offline: 'bg-[#FF6B6B]/15 text-[#FF6B6B] border border-[#FF6B6B]/30',
    active: 'bg-[#00E896]/15 text-[#00E896] border border-[#00E896]/30',
    ended: 'bg-white/10 text-slate-400 border border-white/20',
    pending: 'bg-amber-500/15 text-amber-400 border border-amber-500/30',
    approved: 'bg-[#00E896]/15 text-[#00E896] border border-[#00E896]/30',
    rejected: 'bg-[#FF6B6B]/15 text-[#FF6B6B] border border-[#FF6B6B]/30',
    face_verified: 'bg-[#00D4FF]/15 text-[#00D4FF] border border-[#00D4FF]/40 shadow-sm shadow-[#00D4FF]/20',
    risk_high: 'bg-[#FF6B6B]/20 text-[#FF6B6B] border border-[#FF6B6B]/40 animate-pulse',
    risk_medium: 'bg-amber-500/20 text-amber-300 border border-amber-500/40',
    risk_low: 'bg-[#00E896]/20 text-[#00E896] border border-[#00E896]/40',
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