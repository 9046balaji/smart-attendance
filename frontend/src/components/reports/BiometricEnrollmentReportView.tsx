import React from 'react';
import { ShieldCheck, CheckCircle2 } from 'lucide-react';
import { ResponsiveContainer, PieChart, Pie, Cell, Tooltip as RechartsTooltip } from 'recharts';

interface BiometricEnrollmentReportViewProps {
  reportData: any;
  students: any[];
}

export const BiometricEnrollmentReportView: React.FC<BiometricEnrollmentReportViewProps> = ({
  reportData,
  students,
}) => {
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="bg-cyan-500/10 border border-cyan-500/30 rounded-2xl p-5 text-center">
          <p className="text-3xl font-bold text-cyan-600 dark:text-cyan-400 font-sora">{reportData.totalStudents}</p>
          <p className="text-xs text-slate-600 dark:text-slate-400 font-mono mt-1">Total Enrolled Strength</p>
        </div>
        <div className="bg-emerald-500/10 border border-emerald-500/30 rounded-2xl p-5 text-center">
          <p className="text-3xl font-bold text-emerald-600 dark:text-emerald-400 font-sora">{reportData.enrolledCount}</p>
          <p className="text-xs text-slate-600 dark:text-slate-400 font-mono mt-1">Face Recognition Verified</p>
        </div>
        <div className="bg-rose-500/10 border border-rose-500/30 rounded-2xl p-5 text-center">
          <p className="text-3xl font-bold text-rose-600 dark:text-rose-400 font-sora">{reportData.notEnrolledCount}</p>
          <p className="text-xs text-slate-600 dark:text-slate-400 font-mono mt-1">Pending Onboarding</p>
        </div>
      </div>

      {/* Visual Ring Chart */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6 items-center bg-slate-50/50 dark:bg-slate-900/40 border border-slate-200 dark:border-slate-800 rounded-2xl p-6">
        <div className="h-[220px]">
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Pie
                data={[
                  { name: 'Enrolled', value: reportData.enrolledCount },
                  { name: 'Pending', value: reportData.notEnrolledCount },
                ]}
                cx="50%"
                cy="50%"
                innerRadius={60}
                outerRadius={80}
                paddingAngle={5}
                dataKey="value"
              >
                <Cell fill="#06b6d4" />
                <Cell fill="#f43f5e" />
              </Pie>
              <RechartsTooltip />
            </PieChart>
          </ResponsiveContainer>
        </div>
        <div className="space-y-3 font-mono text-xs">
          <h4 className="font-sora font-bold text-sm text-slate-900 dark:text-white">Biometric Quality & Readiness Distribution</h4>
          <div className="flex items-center justify-between p-3 rounded-xl bg-slate-100 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700/50">
            <span className="text-slate-600 dark:text-slate-400 flex items-center gap-2">
              <ShieldCheck className="w-4 h-4 text-emerald-500" />
              High Quality Embedding Tiers:
            </span>
            <span className="font-bold text-emerald-600 dark:text-emerald-400">{reportData.highQualityCount}</span>
          </div>
          <div className="flex items-center justify-between p-3 rounded-xl bg-slate-100 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700/50">
            <span className="text-slate-600 dark:text-slate-400 flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-cyan-500" />
              Guardian Verified Rate:
            </span>
            <span className="font-bold text-cyan-600 dark:text-cyan-400">
              {((reportData.guardianVerifiedCount / (reportData.totalStudents || 1)) * 100).toFixed(1)}%
            </span>
          </div>
        </div>
      </div>

      {/* Roster Table */}
      <div className="overflow-x-auto rounded-2xl border border-slate-200 dark:border-slate-800 shadow-sm">
        <table className="w-full text-xs font-mono text-left">
          <thead className="bg-slate-100 dark:bg-slate-800/80 text-slate-900 dark:text-white font-sora">
            <tr>
              <th className="px-4 py-3">Student ID</th>
              <th className="px-4 py-3">Name</th>
              <th className="px-4 py-3">Roll No</th>
              <th className="px-4 py-3">Branch</th>
              <th className="px-4 py-3 text-center">Year</th>
              <th className="px-4 py-3 text-center">Section</th>
              <th className="px-4 py-3 text-center">Biometric Status</th>
            </tr>
          </thead>
          <tbody>
            {students.slice(0, 20).map((s, i) => (
              <tr key={s.student_id} className={`border-b border-slate-200 dark:border-slate-800 ${i % 2 === 0 ? 'bg-white dark:bg-slate-900/60' : 'bg-slate-50 dark:bg-slate-900/30'} hover:bg-slate-100 dark:hover:bg-slate-800/40 transition-colors`}>
                <td className="px-4 py-3 text-slate-900 dark:text-slate-200 font-bold">{s.student_id}</td>
                <td className="px-4 py-3 font-sora text-slate-900 dark:text-white font-semibold">{s.name}</td>
                <td className="px-4 py-3 text-slate-700 dark:text-slate-300">{s.roll_number}</td>
                <td className="px-4 py-3 text-slate-700 dark:text-slate-300">{s.department}</td>
                <td className="px-4 py-3 text-center text-slate-700 dark:text-slate-300">{s.year}</td>
                <td className="px-4 py-3 text-center text-slate-700 dark:text-slate-300">{s.section}</td>
                <td className="px-4 py-3 text-center">
                  <span className={`px-2.5 py-1 rounded-full text-[10px] font-semibold font-sora ${s.face_enrolled ? 'bg-emerald-500/20 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30' : 'bg-rose-500/20 text-rose-600 dark:text-rose-400 border border-rose-500/30'}`}>
                    {s.face_enrolled ? 'VERIFIED' : 'PENDING'}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};

export default BiometricEnrollmentReportView;
