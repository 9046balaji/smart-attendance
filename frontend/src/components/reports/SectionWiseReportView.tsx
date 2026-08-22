import React from 'react';

interface SectionWiseReportViewProps {
  reportData: any;
}

export const SectionWiseReportView: React.FC<SectionWiseReportViewProps> = ({ reportData }) => {
  return (
    <div className="space-y-6">
      <div className="overflow-x-auto rounded-2xl border border-slate-200 dark:border-slate-800 shadow-sm">
        <table className="w-full text-xs font-mono text-left">
          <thead className="bg-slate-100 dark:bg-slate-800/80 text-slate-900 dark:text-white font-sora">
            <tr>
              <th className="px-4 py-3">Section</th>
              <th className="px-4 py-3 text-right">Student Count</th>
              <th className="px-4 py-3 text-right">Percentage</th>
              <th className="px-4 py-3 text-center">Capacity Threshold Status</th>
            </tr>
          </thead>
          <tbody>
            {reportData.sections.map((s: any, i: number) => (
              <tr key={s.name} className={`border-b border-slate-200 dark:border-slate-800 ${i % 2 === 0 ? 'bg-white dark:bg-slate-900/60' : 'bg-slate-50 dark:bg-slate-900/30'} hover:bg-slate-100 dark:hover:bg-slate-800/40 transition-colors`}>
                <td className="px-4 py-3 font-sora font-semibold text-slate-900 dark:text-white">Section {s.name}</td>
                <td className="px-4 py-3 text-right text-slate-700 dark:text-slate-300 font-bold">{s.count}</td>
                <td className="px-4 py-3 text-right text-amber-600 dark:text-amber-400 font-bold">{s.percent}%</td>
                <td className="px-4 py-3 text-center">
                  <span className={`px-2.5 py-1 rounded-full text-[10px] font-semibold font-sora ${s.isOverCapacity ? 'bg-rose-500/20 text-rose-600 dark:text-rose-400 border border-rose-500/30' : 'bg-emerald-500/20 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30'}`}>
                    {s.isOverCapacity ? 'OVER CAPACITY (>60)' : 'NORMAL LOAD'}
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

export default SectionWiseReportView;
