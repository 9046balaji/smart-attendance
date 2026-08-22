import React from 'react';
import { BarChart3 } from 'lucide-react';
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip as RechartsTooltip } from 'recharts';

interface BranchWiseReportViewProps {
  reportData: any;
}

export const BranchWiseReportView: React.FC<BranchWiseReportViewProps> = ({ reportData }) => {
  return (
    <div className="space-y-6">
      <div className="h-[280px] p-5 bg-slate-50/50 dark:bg-slate-900/40 border border-slate-200 dark:border-slate-800 rounded-2xl">
        <h4 className="text-xs font-bold font-sora text-slate-900 dark:text-white mb-3 flex items-center gap-2">
          <BarChart3 className="w-4 h-4 text-emerald-500" />
          Department Strength vs Biometric Enrollment Rate
        </h4>
        <ResponsiveContainer width="100%" height="88%">
          <BarChart data={reportData.branches}>
            <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
            <XAxis dataKey="name" tick={{ fill: '#94a3b8', fontSize: 11 }} />
            <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} />
            <RechartsTooltip />
            <Bar dataKey="count" name="Total Strength" fill="#10b981" radius={[6, 6, 0, 0]} />
            <Bar dataKey="enrolled" name="Enrolled" fill="#06b6d4" radius={[6, 6, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>

      <div className="overflow-x-auto rounded-2xl border border-slate-200 dark:border-slate-800 shadow-sm">
        <table className="w-full text-xs font-mono text-left">
          <thead className="bg-slate-100 dark:bg-slate-800/80 text-slate-900 dark:text-white font-sora">
            <tr>
              <th className="px-4 py-3">Branch / Department</th>
              <th className="px-4 py-3 text-right">Student Count</th>
              <th className="px-4 py-3 text-right">Enrolled Count</th>
              <th className="px-4 py-3 text-right">Biometric Rate</th>
              <th className="px-4 py-3">Progress Rate</th>
            </tr>
          </thead>
          <tbody>
            {reportData.branches.map((b: any, i: number) => (
              <tr key={b.name} className={`border-b border-slate-200 dark:border-slate-800 ${i % 2 === 0 ? 'bg-white dark:bg-slate-900/60' : 'bg-slate-50 dark:bg-slate-900/30'} hover:bg-slate-100 dark:hover:bg-slate-800/40 transition-colors`}>
                <td className="px-4 py-3 font-sora font-semibold text-slate-900 dark:text-white">{b.name}</td>
                <td className="px-4 py-3 text-right text-slate-700 dark:text-slate-300 font-bold">{b.count}</td>
                <td className="px-4 py-3 text-right text-slate-700 dark:text-slate-300">{b.enrolled}</td>
                <td className="px-4 py-3 text-right font-bold text-emerald-600 dark:text-emerald-400">{b.enrolledRate}%</td>
                <td className="px-4 py-3">
                  <div className="w-full bg-slate-200 dark:bg-slate-800 rounded-full h-2">
                    <div 
                      className="bg-emerald-500 h-2 rounded-full transition-all duration-500" 
                      style={{ width: `${b.enrolledRate}%` }}
                    />
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};

export default BranchWiseReportView;
