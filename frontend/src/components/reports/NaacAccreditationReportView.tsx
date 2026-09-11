import React from 'react';
import { Award, Loader2 } from 'lucide-react';

interface NaacAccreditationReportViewProps {
  students: any[];
  attendanceData: any[];
  attendanceLoading: boolean;
}

export const NaacAccreditationReportView: React.FC<NaacAccreditationReportViewProps> = ({
  students,
  attendanceData,
  attendanceLoading,
}) => {
  return (
    <div className="space-y-6">
      <div className="flex items-center gap-4 p-5 rounded-2xl border border-emerald-500/30 bg-emerald-500/10">
        <Award className="size-icon-tile text-emerald-500 shrink-0" />
        <div>
          <p className="font-semibold text-emerald-800 dark:text-emerald-300 text-sm font-sora">
            NAAC/NBA Accreditation Alignment Ledger (Criteria 2.2.1 & 2.6.3 Audit Compliance)
          </p>
          <p className="text-xs text-slate-600 dark:text-slate-400 font-mono mt-1 leading-relaxed">
            Continuous biometric evaluation ledger supporting institutional accreditation pass percentage and student learning outcome audits.
          </p>
        </div>
      </div>

      {attendanceLoading ? (
        <div className="flex flex-col items-center justify-center py-12">
          <Loader2 className="size-icon-tile text-emerald-500 animate-spin mb-4" />
          <p className="text-slate-600 dark:text-slate-400 font-mono text-xs">Calculating accreditation audit compliance metrics...</p>
        </div>
      ) : (
        <div className="overflow-x-auto rounded-2xl border border-slate-200 dark:border-slate-800 shadow-sm">
          <table className="w-full text-xs font-mono text-left">
            <thead className="bg-slate-100 dark:bg-slate-800/80 text-slate-900 dark:text-white font-sora">
              <tr>
                <th className="px-4 py-3">Branch / Dept</th>
                <th className="px-4 py-3 text-center">Total Strength</th>
                <th className="px-4 py-3 text-center">Biometric Verification Rate</th>
                <th className="px-4 py-3 text-center">Avg Attendance %</th>
                <th className="px-4 py-3 text-center">Accreditation Passable % (&gt;=75%)</th>
                <th className="px-4 py-3 text-center">Barred % (&lt;65%)</th>
              </tr>
            </thead>
            <tbody>
              {(() => {
                const branchMap: Record<string, { total: number; enrolled: number }> = {};
                students.forEach(s => {
                  if (!branchMap[s.department]) branchMap[s.department] = { total: 0, enrolled: 0 };
                  branchMap[s.department].total += 1;
                  if (s.face_enrolled) branchMap[s.department].enrolled += 1;
                });

                return Object.entries(branchMap).map(([branch, info]) => {
                  const matchingAttendance = (attendanceData ?? []).filter(row => {
                    const stud = students.find(s => s.student_id === row.student_id);
                    return stud && stud.department === branch;
                  });
                  
                  const count = matchingAttendance.length;
                  const sum = matchingAttendance.reduce((s, r) => s + r.overall_percentage, 0);
                  const barred = matchingAttendance.filter(r => r.subjects.some((s: any) => s.eligibility === 'barred')).length;
                  const eligible = matchingAttendance.filter(r => !r.subjects.some((s: any) => s.eligibility === 'barred' || s.eligibility === 'conditional')).length;
                  
                  const bioPct = info.total > 0 ? ((info.enrolled / info.total) * 100).toFixed(1) : '0.0';
                  const avgAtt = count > 0 ? (sum / count).toFixed(1) : '0.0';
                  const eligiblePct = count > 0 ? ((eligible / count) * 100).toFixed(1) : '0.0';
                  const barredPct = count > 0 ? ((barred / count) * 100).toFixed(1) : '0.0';
                  
                  return (
                    <tr key={branch} className="hover:bg-slate-100 dark:hover:bg-slate-800/40 border-b border-slate-200 dark:border-slate-800 transition-colors">
                      <td className="px-4 py-3 font-semibold text-slate-900 dark:text-white font-sora">{branch}</td>
                      <td className="px-4 py-3 text-center text-slate-700 dark:text-slate-300 font-bold">{info.total}</td>
                      <td className="px-4 py-3 text-center font-medium text-slate-700 dark:text-slate-300">{bioPct}%</td>
                      <td className="px-4 py-3 text-center font-medium text-slate-700 dark:text-slate-300">{avgAtt}%</td>
                      <td className="px-4 py-3 text-center text-emerald-600 dark:text-emerald-400 font-semibold">{eligiblePct}%</td>
                      <td className="px-4 py-3 text-center text-rose-600 dark:text-rose-400 font-semibold">{barredPct}%</td>
                    </tr>
                  );
                });
              })()}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};

export default NaacAccreditationReportView;
