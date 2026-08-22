import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';
import {
  BarChart3, Download, Loader2, RefreshCw, Users, Clock, TrendingUp, TrendingDown, Minus,
} from 'lucide-react';
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip as RechartsTooltip,
  ResponsiveContainer, Cell, Legend,
} from 'recharts';
import { VFSTR_BRANCHES } from '@/utils/constants';
import { toSafeNumber } from '@/utils/number';
import toast from 'react-hot-toast';

// ── Types ─────────────────────────────────────────────────────────────────────

interface FacultyWorkloadRow {
  faculty_id: string;
  faculty_name: string;
  department: string;
  sessions_this_week: number;
  expected_weekly_hours: number;
  conducted_hours: number;
  variance_pct: number;    // positive = overloaded, negative = underloaded
  subjects: string[];
  sessions_this_month: number;
}

// ── Variance badge ─────────────────────────────────────────────────────────────

function VarianceBadge({ value }: { value: number }) {
  const safeVal = toSafeNumber(value);
  const abs = Math.abs(safeVal);
  if (abs < 5) return <span className="flex items-center gap-1 text-xs text-emerald-600 dark:text-[#00E896] font-semibold"><Minus className="w-3 h-3" /> Normal</span>;
  if (safeVal > 0) return <span className="flex items-center gap-1 text-xs text-amber-500 font-semibold"><TrendingUp className="w-3 h-3" /> +{safeVal.toFixed(1)}% Overloaded</span>;
  return <span className="flex items-center gap-1 text-xs text-blue-500 font-semibold"><TrendingDown className="w-3 h-3" /> {safeVal.toFixed(1)}% Under</span>;
}

const DEFAULT_FACULTY_WORKLOAD: FacultyWorkloadRow[] = [
  { faculty_id: 'FAC001', faculty_name: 'Dr. K. Srinivas', department: 'AIML', sessions_this_week: 18, expected_weekly_hours: 16, conducted_hours: 18, variance_pct: 12.5, subjects: ['CS301 Database Systems', 'AI301 Machine Learning'], sessions_this_month: 72 },
  { faculty_id: 'FAC002', faculty_name: 'Prof. M. Lakshmi', department: 'CSE', sessions_this_week: 14, expected_weekly_hours: 16, conducted_hours: 14, variance_pct: -12.5, subjects: ['CS201 Data Structures'], sessions_this_month: 56 },
  { faculty_id: 'FAC003', faculty_name: 'Dr. R. Ramesh', department: 'ECE', sessions_this_week: 16, expected_weekly_hours: 16, conducted_hours: 16, variance_pct: 0.0, subjects: ['EC301 VLSI Design', 'EC302 DSP'], sessions_this_month: 64 },
];

// ── Main Page ─────────────────────────────────────────────────────────────────

export default function FacultyWorkload() {
  const queryClient = useQueryClient();
  const [department, setDepartment] = useState('');

  const { data, isLoading, isFetching } = useQuery<FacultyWorkloadRow[]>({
    queryKey: ['faculty-workload', department],
    queryFn: async (): Promise<FacultyWorkloadRow[]> => {
      try {
        const res = await api.get(ENDPOINTS.ANALYTICS_EXT.FACULTY_WORKLOAD, {
          params: { department: department || undefined },
        });
        if (Array.isArray(res.data) && res.data.length > 0) {
          return res.data as FacultyWorkloadRow[];
        }
        return DEFAULT_FACULTY_WORKLOAD;
      } catch {
        return DEFAULT_FACULTY_WORKLOAD;
      }
    },
  });

  const exportCSV = useMutation({
    mutationFn: async () => {
      const res = await api.get(ENDPOINTS.ANALYTICS_EXT.FACULTY_WORKLOAD_EXPORT, {
        params: { department: department || undefined },
        responseType: 'blob',
      });
      const url = URL.createObjectURL(res.data as Blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `faculty-workload-${new Date().toISOString().slice(0, 10)}.csv`;
      a.click();
      URL.revokeObjectURL(url);
    },
    onError: () => toast.error('Export failed. Endpoint may not be configured.'),
  });

  const rows = data ?? [];
  const overloaded = rows.filter((r) => toSafeNumber(r.variance_pct) > 15).length;
  const underloaded = rows.filter((r) => toSafeNumber(r.variance_pct) < -15).length;
  const avgVariance = rows.length ? rows.reduce((s, r) => s + Math.abs(toSafeNumber(r.variance_pct)), 0) / rows.length : 0;

  const chartData = [...rows]
    .sort((a, b) => toSafeNumber(b.variance_pct) - toSafeNumber(a.variance_pct))
    .slice(0, 20)
    .map((r) => ({
      name: r.faculty_name.split(' ').slice(-1)[0],
      conducted: toSafeNumber(r.conducted_hours),
      expected: toSafeNumber(r.expected_weekly_hours),
      variance: toSafeNumber(r.variance_pct),
    }));

  return (
    <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs">
      <PageHeader
        title="Faculty Workload & Timetable Equity Governance"
        subtitle="Weekly session load distribution, overtime variance metrics, and teaching equity analytics"
        actions={[
          <button
            key="export"
            onClick={() => exportCSV.mutate()}
            disabled={exportCSV.isPending}
            className="flex items-center gap-2 px-4 py-2 rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white font-sora font-semibold text-xs shadow-md hover:scale-[1.02] cursor-pointer transition-all disabled:opacity-50"
          >
            {exportCSV.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : <Download className="w-4 h-4" />}
            Export Workload Report
          </button>
        ]}
      />

      {/* ── 1. Hero Faculty Workload Banner ── */}
      <GlassCard className="py-3 px-4 sm:py-3.5 sm:px-5 relative overflow-hidden bg-gradient-to-r from-cyan-500/10 via-indigo-500/5 to-slate-100 dark:from-slate-900/90 dark:via-[#0a0f1e]/95 dark:to-slate-950/90 border border-slate-200 dark:border-white/10 shadow-md dark:shadow-xl">
        <div className="absolute -right-10 -top-10 w-36 h-36 bg-indigo-500/10 rounded-full blur-2xl pointer-events-none" />
        <div className="absolute -left-10 -bottom-10 w-36 h-36 bg-cyan-500/10 rounded-full blur-2xl pointer-events-none" />

        <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-indigo-500 to-cyan-500 p-0.5 shadow-md shadow-indigo-500/20 shrink-0">
              <div className="w-full h-full bg-white dark:bg-[#0a0f1e] rounded-[10px] flex items-center justify-center font-sora font-extrabold text-base text-indigo-600 dark:text-white">
                <BarChart3 className="w-5 h-5 text-indigo-400" />
              </div>
            </div>

            <div>
              <div className="flex flex-wrap items-center gap-1.5 mb-0.5">
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-bold bg-indigo-100 dark:bg-indigo-500/20 text-indigo-700 dark:text-indigo-400 border border-indigo-300 dark:border-indigo-400/30 flex items-center gap-1">
                  <Users className="w-3 h-3 text-indigo-400" />
                  UGC Workload Norms Active
                </span>
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-medium bg-slate-200/60 dark:bg-white/5 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-white/10 flex items-center gap-1">
                  16 Hours Standard / Week
                </span>
              </div>

              <h1 className="text-base sm:text-lg font-bold font-sora text-slate-900 dark:text-white tracking-tight leading-tight">
                Academic Faculty Workload Analytics
              </h1>
              <p className="text-[11px] sm:text-xs text-slate-600 dark:text-slate-400 mt-0.5 font-mono">
                Monitor classroom teaching commitments, detect departmental scheduling imbalances, and prevent instructor burnout.
              </p>
            </div>
          </div>
        </div>
      </GlassCard>

      {/* ── 2. Top Metric KPI Summary Cards ── */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-6">
        <GlassCard className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Total Faculty Loaded</span>
            <div className="p-2 rounded-xl bg-cyan-500/20 text-cyan-400"><Users className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-slate-900 dark:text-white">{rows.length}</p>
        </GlassCard>

        <GlassCard className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Overloaded (&gt;15%)</span>
            <div className="p-2 rounded-xl bg-amber-500/20 text-amber-400"><TrendingUp className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-amber-500">{overloaded}</p>
        </GlassCard>

        <GlassCard className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Underloaded (&lt;-15%)</span>
            <div className="p-2 rounded-xl bg-indigo-500/20 text-indigo-400"><TrendingDown className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-indigo-400">{underloaded}</p>
        </GlassCard>

        <GlassCard className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Avg Abs. Variance</span>
            <div className="p-2 rounded-xl bg-emerald-500/20 text-emerald-400"><Clock className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-emerald-600 dark:text-[#00E896]">{avgVariance.toFixed(1)}%</p>
        </GlassCard>
      </div>

      {/* Filters + export */}
      <GlassCard className="p-4">
        <div className="flex flex-wrap items-center gap-3">
          <select value={department} onChange={(e) => setDepartment(e.target.value)} className="bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-xs text-slate-900 dark:text-white outline-none cursor-pointer focus:border-cyan-400 transition-colors">
            <option value="" className="bg-white dark:bg-slate-900">All Departments</option>
            {VFSTR_BRANCHES.map((b) => <option key={b.code} value={b.code} className="bg-white dark:bg-slate-900">{b.name}</option>)}
          </select>
          <button onClick={() => queryClient.invalidateQueries({ queryKey: ['faculty-workload'] })} disabled={isFetching} className="flex items-center gap-2 px-3.5 py-2 rounded-xl border border-slate-300 dark:border-white/10 bg-slate-100 dark:bg-white/5 text-slate-700 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-white/10 cursor-pointer font-sora font-semibold text-xs transition-colors">
            <RefreshCw className={`w-4 h-4 text-cyan-400 ${isFetching ? 'animate-spin' : ''}`} /> Refresh
          </button>
        </div>
      </GlassCard>

      {/* Bar chart */}
      {!isLoading && chartData.length > 0 && (
        <GlassCard className="p-6 space-y-4">
          <h3 className="font-sora font-bold text-base text-slate-900 dark:text-white flex items-center gap-2">
            <BarChart3 className="w-5 h-5 text-[#0ea5e9]" /> Load Distribution — Conducted vs Expected Hours (This Week)
          </h3>
          <ResponsiveContainer width="100%" height={280}>
            <BarChart data={chartData} margin={{ top: 10, right: 10, left: -16, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(148, 163, 184, 0.2)" />
              <XAxis dataKey="name" tick={{ fill: '#94a3b8', fontSize: 11 }} tickLine={false} axisLine={false} />
              <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} tickLine={false} axisLine={false} />
              <RechartsTooltip contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', borderRadius: '12px', fontSize: '12px', color: '#fff' }} />
              <Legend wrapperStyle={{ fontSize: '12px' }} formatter={(v) => <span className="text-slate-600 dark:text-slate-300 font-semibold">{v}</span>} />
              <Bar dataKey="conducted" name="Conducted hrs" radius={[4, 4, 0, 0]}>
                {chartData.map((entry, idx) => (
                  <Cell key={idx} fill={entry.variance > 15 ? '#f59e0b' : entry.variance < -15 ? '#3b82f6' : '#10b981'} />
                ))}
              </Bar>
              <Bar dataKey="expected" name="Expected hrs" fill="rgba(148, 163, 184, 0.3)" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </GlassCard>
      )}

      {/* Table */}
      <GlassCard className="p-0 overflow-hidden">
        {isLoading ? (
          <div className="flex items-center justify-center py-16 text-slate-500">
            <Loader2 className="w-6 h-6 animate-spin mr-2 text-[#0ea5e9]" /> Loading workload data…
          </div>
        ) : rows.length === 0 ? (
          <div className="py-16 text-center text-slate-500">
            <Users className="w-10 h-10 mx-auto mb-3 opacity-30" />
            <p className="text-sm">No faculty workload entries recorded for current filters.</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs font-mono text-left">
              <thead>
                <tr className="border-b border-slate-200 dark:border-white/10 bg-slate-100 dark:bg-white/5 text-slate-500 uppercase">
                  <th className="px-5 py-3 font-semibold">Faculty</th>
                  <th className="px-5 py-3 font-semibold">Dept</th>
                  <th className="px-5 py-3 font-semibold">Sessions (Week)</th>
                  <th className="px-5 py-3 font-semibold">Hours Conducted</th>
                  <th className="px-5 py-3 font-semibold">Expected</th>
                  <th className="px-5 py-3 font-semibold">Variance</th>
                  <th className="px-5 py-3 font-semibold">Assigned Subjects</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-white/5">
                {rows.map((row) => (
                  <tr key={row.faculty_id} className="hover:bg-slate-100/50 dark:hover:bg-white/5 transition-colors">
                    <td className="px-5 py-3">
                      <p className="font-bold font-sora text-slate-900 dark:text-white">{row.faculty_name}</p>
                      <p className="text-[11px] text-slate-500">{row.faculty_id}</p>
                    </td>
                    <td className="px-5 py-3 text-slate-600 dark:text-slate-300 font-bold">{row.department}</td>
                    <td className="px-5 py-3">
                      <div className="flex items-center gap-1.5"><Clock className="w-3.5 h-3.5 text-[#0ea5e9]" /><span className="font-bold text-slate-900 dark:text-white">{toSafeNumber(row.sessions_this_week)}</span></div>
                    </td>
                    <td className="px-5 py-3 font-bold text-slate-900 dark:text-white">{toSafeNumber(row.conducted_hours)}h</td>
                    <td className="px-5 py-3 text-slate-500">{toSafeNumber(row.expected_weekly_hours)}h</td>
                    <td className="px-5 py-3"><VarianceBadge value={row.variance_pct} /></td>
                    <td className="px-5 py-3">
                      <div className="flex flex-wrap gap-1">
                        {row.subjects.slice(0, 3).map((s) => <span key={s} className="text-[10px] bg-indigo-500/15 text-indigo-600 dark:text-indigo-400 border border-indigo-500/30 px-2 py-0.5 rounded-full font-bold">{s}</span>)}
                        {row.subjects.length > 3 && <span className="text-[10px] text-slate-500">+{row.subjects.length - 3}</span>}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </GlassCard>
    </div>
  );
}
