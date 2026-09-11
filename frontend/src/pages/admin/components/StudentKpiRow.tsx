import GlassCard from '@/components/ui/GlassCard';
import { Camera, CheckCircle, UploadCloud, Users } from 'lucide-react';

/**
 * T7.2 — the student registry's KPI row, lifted out of Students.tsx.
 *
 * Students.tsx was 781 lines. This block was ~35 of them and is pure
 * presentation over a single `statCards` object, so it lifts cleanly: one prop
 * in, four tiles out, nothing else taken from the enclosing scope.
 *
 * The JSX is unchanged — a move, not a redesign.
 */

export interface StudentStatCards {
  faceEnrolled: number;
  pendingEnrollment: number;
  total: number;
}

export function StudentKpiRow({ statCards }: { statCards: StudentStatCards }): JSX.Element {
  return (
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-6">
        <GlassCard glow="cyan" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Total Enrolled Students</span>
            <div className="p-2 rounded-xl bg-cyan-500/20 text-cyan-400"><Users className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-slate-900 dark:text-white">{statCards.total}</p>
        </GlassCard>

        <GlassCard glow="green" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Vector Enrolled</span>
            <div className="p-2 rounded-xl bg-emerald-500/20 text-emerald-400"><CheckCircle className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-emerald-600 dark:text-[#00E896]">{statCards.faceEnrolled}</p>
        </GlassCard>

        <GlassCard glow="amber" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Pending Biometrics</span>
            <div className="p-2 rounded-xl bg-amber-500/20 text-amber-400"><Camera className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-amber-500">{statCards.pendingEnrollment}</p>
        </GlassCard>

        <GlassCard glow="violet" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Enrollment Coverage</span>
            <div className="p-2 rounded-xl bg-indigo-500/20 text-indigo-400"><UploadCloud className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-indigo-400">
            {statCards.total ? Math.round((statCards.faceEnrolled / statCards.total) * 100) : 0}%
          </p>
        </GlassCard>
      </div>
  );
}

StudentKpiRow.displayName = 'StudentKpiRow';
export default StudentKpiRow;
