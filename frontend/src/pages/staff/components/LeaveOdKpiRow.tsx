import GlassCard from '@/components/ui/GlassCard';
import { AlertTriangle, Clock, GraduationCap, ShieldCheck } from 'lucide-react';

/**
 * T7.2 — the leave/OD KPI row, lifted out of LeaveOD.tsx.
 *
 * LeaveOD.tsx was 915 lines. This block was ~69 of them.
 *
 * It reached into four TanStack query objects from the enclosing scope, but
 * only for four scalars — `odQuery.data?.total`, `condonationQuery.data?.total`,
 * `holidaysQuery.data?.length` and a filtered count. Passing whole query
 * objects would have carried loading and error state this row never reads, so
 * the props are the four numbers themselves and the derivation stays with the
 * queries in the parent.
 *
 * The JSX is otherwise unchanged — a move, not a redesign.
 */

export interface LeaveOdKpiRowProps {
  odTotal?: number;
  condonationTotal?: number;
  holidayCount?: number;
  /** Condonations approved by the HOD and now awaiting the VC. */
  awaitingVcCount: number;
}

export function LeaveOdKpiRow({
  odTotal,
  condonationTotal,
  holidayCount,
  awaitingVcCount,
}: LeaveOdKpiRowProps): JSX.Element {
  return (
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <GlassCard glow="cyan" animate className="p-4 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">
              Active OD Requests
            </span>
            <div className="p-2 rounded-xl bg-cyan-500/20 text-cyan-400">
              <ShieldCheck className="w-4 h-4" />
            </div>
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-xl font-bold font-sora text-slate-900 dark:text-white">
              {odTotal ?? 0}
            </span>
            <span className="text-xs font-mono font-bold text-cyan-400">Pending Review</span>
          </div>
        </GlassCard>

        <GlassCard glow="violet" animate className="p-4 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">
              Condonation Petitions
            </span>
            <div className="p-2 rounded-xl bg-indigo-500/20 text-indigo-400">
              <GraduationCap className="w-4 h-4" />
            </div>
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-xl font-bold font-sora text-slate-900 dark:text-white">
              {condonationTotal ?? 0}
            </span>
            <span className="text-xs font-mono font-bold text-indigo-400">Under Evaluation</span>
          </div>
        </GlassCard>

        <GlassCard glow="amber" animate className="p-4 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">
              VC Escalation Queue
            </span>
            <div className="p-2 rounded-xl bg-amber-500/20 text-amber-400">
              <AlertTriangle className="w-4 h-4" />
            </div>
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-xl font-bold font-sora text-slate-900 dark:text-white">
              {awaitingVcCount}
            </span>
            <span className="text-xs font-mono font-bold text-amber-500">Awaiting Final Order</span>
          </div>
        </GlassCard>

        <GlassCard glow="green" animate className="p-4 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">
              Academic Holidays
            </span>
            <div className="p-2 rounded-xl bg-emerald-500/20 text-emerald-400">
              <Clock className="w-4 h-4" />
            </div>
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-xl font-bold font-sora text-slate-900 dark:text-white">
              {holidayCount ?? 0}
            </span>
            <span className="text-xs font-mono font-bold text-emerald-400">Approved Dates</span>
          </div>
        </GlassCard>
      </div>
  );
}

LeaveOdKpiRow.displayName = 'LeaveOdKpiRow';
export default LeaveOdKpiRow;
