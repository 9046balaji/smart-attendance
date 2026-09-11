import React from 'react';
import { Loader2, AlertTriangle } from 'lucide-react';

interface AttendanceCondonationReportViewProps {
  reportData: any;
  attendanceData: any[];
  attendanceLoading: boolean;
}

export const AttendanceCondonationReportView: React.FC<AttendanceCondonationReportViewProps> = ({
  reportData,
  attendanceData,
  attendanceLoading,
}) => {
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <div className="bg-cyan-500/10 border border-cyan-500/30 rounded-2xl p-5 text-center">
          <p className="text-3xl font-bold text-cyan-600 dark:text-cyan-400 font-sora">{attendanceData?.length || reportData.totalStudents}</p>
          <p className="text-xs text-slate-600 dark:text-slate-400 font-mono mt-1">Total Audit Records</p>
        </div>
        <div className="bg-emerald-500/10 border border-emerald-500/30 rounded-2xl p-5 text-center">
          <p className="text-3xl font-bold text-emerald-600 dark:text-emerald-400 font-sora">{reportData.eligibleCount}</p>
          <p className="text-xs text-slate-600 dark:text-slate-400 font-mono mt-1">Exam Eligible (&gt;=75%)</p>
        </div>
        <div className="bg-amber-500/10 border border-amber-500/30 rounded-2xl p-5 text-center">
          <p className="text-3xl font-bold text-amber-600 dark:text-amber-400 font-sora">{reportData.condonableCount}</p>
          <p className="text-xs text-slate-600 dark:text-slate-400 font-mono mt-1">Condonable (65-74%)</p>
        </div>
        <div className="bg-rose-500/10 border border-rose-500/30 rounded-2xl p-5 text-center">
          <p className="text-3xl font-bold text-rose-600 dark:text-rose-400 font-sora">${reportData.estimatedCondonationFees}</p>
          <p className="text-xs text-slate-600 dark:text-slate-400 font-mono mt-1">Condonation Fee Liability</p>
        </div>
      </div>

      {attendanceLoading ? (
        <div className="flex flex-col items-center justify-center py-12">
          <Loader2 className="size-icon-tile text-cyan-500 animate-spin mb-4" />
          <p className="text-slate-600 dark:text-slate-400 font-mono text-xs">Loading attendance audit data...</p>
        </div>
      ) : !attendanceData || attendanceData.length === 0 ? (
        <div className="text-center py-12">
          <AlertTriangle className="size-icon-state text-amber-500 mx-auto mb-4" />
          <h3 className="text-xl font-bold text-slate-900 dark:text-white mb-2 font-sora">No Data Available</h3>
          <p className="text-slate-600 dark:text-slate-400 font-mono text-xs">No attendance records found for the current filters.</p>
        </div>
      ) : (
        <div className="overflow-x-auto rounded-2xl border border-slate-200 dark:border-slate-800 shadow-sm">
          <table className="w-full text-xs font-mono text-left">
            <thead className="bg-slate-100 dark:bg-slate-800/80 text-slate-900 dark:text-white font-sora">
              <tr>
                <th className="px-4 py-3">Student ID</th>
                <th className="px-4 py-3">Name</th>
                <th className="px-4 py-3">Roll No</th>
                <th className="px-4 py-3 text-right">Overall %</th>
                <th className="px-4 py-3 text-center">Eligibility Status</th>
              </tr>
            </thead>
            <tbody>
              {attendanceData.slice(0, 50).map((row: any, i: number) => {
                const hasBarred = row.subjects.some((s: any) => s.eligibility === 'barred');
                const hasConditional = row.subjects.some((s: any) => s.eligibility === 'conditional');
                return (
                  <tr key={row.student_id} className={`border-b border-slate-200 dark:border-slate-800 ${i % 2 === 0 ? 'bg-white dark:bg-slate-900/60' : 'bg-slate-50 dark:bg-slate-900/30'} hover:bg-slate-100 dark:hover:bg-slate-800/40 transition-colors`}>
                    <td className="px-4 py-3 text-slate-900 dark:text-slate-200 font-bold">{row.student_id}</td>
                    <td className="px-4 py-3 font-sora font-semibold text-slate-900 dark:text-white">{row.student_name}</td>
                    <td className="px-4 py-3 text-slate-700 dark:text-slate-300">{row.roll_number || '-'}</td>
                    <td className="px-4 py-3 text-right font-bold text-slate-900 dark:text-white">
                      {(row.overall_percentage ?? 0).toFixed(1)}%
                    </td>
                    <td className="px-4 py-3 text-center">
                      <span className={`px-2.5 py-1 rounded-full text-[10px] font-semibold font-sora ${
                        hasBarred ? 'bg-rose-500/20 text-rose-600 dark:text-rose-400 border border-rose-500/30' :
                        hasConditional ? 'bg-amber-500/20 text-amber-600 dark:text-amber-400 border border-amber-500/30' :
                        'bg-emerald-500/20 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30'
                      }`}>
                        {hasBarred ? 'BARRED (<65%)' : hasConditional ? 'CONDONABLE' : 'ELIGIBLE'}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};

export default AttendanceCondonationReportView;
