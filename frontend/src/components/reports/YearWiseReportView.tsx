import React from 'react';

interface YearWiseReportViewProps {
  reportData: any;
}

export const YearWiseReportView: React.FC<YearWiseReportViewProps> = ({ reportData }) => {
  return (
    <div className="space-y-6">
      <div className="overflow-x-auto rounded-2xl border border-slate-200 dark:border-slate-800 shadow-sm">
        <table className="w-full text-xs font-mono text-left">
          <thead className="bg-slate-100 dark:bg-slate-800/80 text-slate-900 dark:text-white font-sora">
            <tr>
              <th className="px-4 py-3">Academic Year</th>
              <th className="px-4 py-3 text-right">Student Count</th>
              <th className="px-4 py-3 text-right">Distribution %</th>
              <th className="px-4 py-3">Cohort Capacity Progress</th>
            </tr>
          </thead>
          <tbody>
            {reportData.years.map((y: any, i: number) => (
              <tr key={y.year} className={`border-b border-slate-200 dark:border-slate-800 ${i % 2 === 0 ? 'bg-white dark:bg-slate-900/60' : 'bg-slate-50 dark:bg-slate-900/30'} hover:bg-slate-100 dark:hover:bg-slate-800/40 transition-colors`}>
                <td className="px-4 py-3 font-sora font-semibold text-slate-900 dark:text-white">Year {y.year}</td>
                <td className="px-4 py-3 text-right text-slate-700 dark:text-slate-300 font-bold">{y.count}</td>
                <td className="px-4 py-3 text-right text-violet-600 dark:text-violet-400 font-bold">{y.percent}%</td>
                <td className="px-4 py-3">
                  <div className="w-full bg-slate-200 dark:bg-slate-800 rounded-full h-2">
                    <div 
                      className="bg-violet-500 h-2 rounded-full transition-all duration-500" 
                      style={{ width: `${y.percent}%` }}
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

export default YearWiseReportView;
