import React from 'react';

interface ExecutiveSummaryReportViewProps {
  reportData: any;
}

export const ExecutiveSummaryReportView: React.FC<ExecutiveSummaryReportViewProps> = ({ reportData }) => {
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div className="bg-cyan-500/10 border border-cyan-500/30 rounded-2xl p-5 text-center">
          <p className="text-xl sm:text-2xl font-bold text-cyan-600 dark:text-cyan-400 font-sora">{reportData.totalStudents}</p>
          <p className="text-xs text-slate-600 dark:text-slate-400 font-mono mt-1">Total Students</p>
        </div>
        <div className="bg-emerald-500/10 border border-emerald-500/30 rounded-2xl p-5 text-center">
          <p className="text-xl sm:text-2xl font-bold text-emerald-600 dark:text-emerald-400 font-sora">{reportData.branches.length}</p>
          <p className="text-xs text-slate-600 dark:text-slate-400 font-mono mt-1">Active Branches</p>
        </div>
        <div className="bg-violet-500/10 border border-violet-500/30 rounded-2xl p-5 text-center">
          <p className="text-xl sm:text-2xl font-bold text-violet-600 dark:text-violet-400 font-sora">{reportData.years.length}</p>
          <p className="text-xs text-slate-600 dark:text-slate-400 font-mono mt-1">Academic Years</p>
        </div>
        <div className="bg-amber-500/10 border border-amber-500/30 rounded-2xl p-5 text-center">
          <p className="text-xl sm:text-2xl font-bold text-amber-600 dark:text-amber-400 font-sora">{reportData.sections.length}</p>
          <p className="text-xs text-slate-600 dark:text-slate-400 font-mono mt-1">Sections Managed</p>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6 font-mono text-xs">
        <div className="bg-slate-50/50 dark:bg-slate-900/40 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 space-y-3">
          <h4 className="font-sora font-bold text-sm text-slate-900 dark:text-white">Top Branches Strength Breakdown</h4>
          {reportData.branches.slice(0, 5).map((b: any) => (
            <div key={b.name} className="flex justify-between items-center py-2 border-b border-slate-200 dark:border-slate-800">
              <span className="text-slate-700 dark:text-slate-300 font-sora font-semibold">{b.name}</span>
              <span className="text-slate-900 dark:text-white font-bold">{b.count} ({b.percent}%)</span>
            </div>
          ))}
        </div>
        <div className="bg-slate-50/50 dark:bg-slate-900/40 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 space-y-3">
          <h4 className="font-sora font-bold text-sm text-slate-900 dark:text-white">Cohort Distribution Breakdown</h4>
          {reportData.years.map((y: any) => (
            <div key={y.year} className="flex justify-between items-center py-2 border-b border-slate-200 dark:border-slate-800">
              <span className="text-slate-700 dark:text-slate-300 font-sora font-semibold">Year {y.year}</span>
              <span className="text-slate-900 dark:text-white font-bold">{y.count} ({y.percent}%)</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

export default ExecutiveSummaryReportView;
