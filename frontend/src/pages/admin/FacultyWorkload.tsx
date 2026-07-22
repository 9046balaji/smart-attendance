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
  const abs = Math.abs(value);
  if (abs < 5) return <span className="flex items-center gap-1 text-xs text-emerald-400 font-semibold"><Minus className="w-3 h-3" /> Normal</span>;
  if (value > 0) return <span className="flex items-center gap-1 text-xs text-amber-400 font-semibold"><TrendingUp className="w-3 h-3" /> +{value.toFixed(1)}% Overloaded</span>;
  return <span className="flex items-center gap-1 text-xs text-blue-400 font-semibold"><TrendingDown className="w-3 h-3" /> {value.toFixed(1)}% Under</span>;
}

// ── Main Page ─────────────────────────────────────────────────────────────────

export default function FacultyWorkload() {
  const queryClient = useQueryClient();
  const [department, setDepartment] = useState('');

  const { data, isLoading, isFetching } = useQuery<FacultyWorkloadRow[]>({
    queryKey: ['faculty-workload', department],
    queryFn: async () => {
      try {
        const res = await api.get(ENDPOINTS.ANALYTICS_EXT.FACULTY_WORKLOAD, {
          params: { department: department || undefined },
        });
        return res.data as FacultyWorkloadRow[];
      } catch {
        return [];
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
  const overloaded = rows.filter((r) => r.variance_pct > 15).length;
  const underloaded = rows.filter((r) => r.variance_pct < -15).length;
  const avgVariance = rows.length ? rows.reduce((s, r) => s + Math.abs(r.variance_pct), 0) / rows.length : 0;

  const chartData = [...rows]
    .sort((a, b) => b.variance_pct - a.variance_pct)
    .slice(0, 20)
    .map((r) => ({
      name: r.faculty_name.split(' ').slice(-1)[0], // last name for brevity
      conducted: r.conducted_hours,
      expected: r.expected_weekly_hours,
      variance: r.variance_pct,
    }));

  return (
    <div className="space-y-6">
      <PageHeader
        title="Faculty Workload Reporter"
        subtitle="Session load variance analytics · Payroll & timetable equity monitoring"
      />

      {/* Stats bar */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <GlassCard className="p-4">
          <p className="text-sm text-muted">Faculty Loaded</p>
          <p className="text-2xl font-sora font-bold text-primary mt-1">{rows.length}</p>
        </GlassCard>
        <GlassCard className="p-4">
          <p className="text-sm text-muted">Overloaded (&gt;15%)</p>
          <p className="text-2xl font-sora font-bold text-amber-400 mt-1">{overloaded}</p>
        </GlassCard>
        <GlassCard className="p-4">
          <p className="text-sm text-muted">Underloaded (&lt;-15%)</p>
          <p className="text-2xl font-sora font-bold text-blue-400 mt-1">{underloaded}</p>
        </GlassCard>
        <GlassCard className="p-4">
          <p className="text-sm text-muted">Avg Abs. Variance</p>
          <p className="text-2xl font-sora font-bold text-slate-300 mt-1">{avgVariance.toFixed(1)}%</p>
        </GlassCard>
      </div>

      {/* Filters + export */}
      <div className="flex flex-wrap items-center gap-3">
        <select value={department} onChange={(e) => setDepartment(e.target.value)} className="bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2 text-sm text-slate-300">
          <option value="">All Departments</option>
          {VFSTR_BRANCHES.map((b) => <option key={b.code} value={b.code}>{b.name}</option>)}
        </select>
        <button onClick={() => queryClient.invalidateQueries({ queryKey: ['faculty-workload'] })} disabled={isFetching} className="flex items-center gap-2 px-3 py-2 rounded-lg border border-white/10 bg-white/5 text-sm text-slate-300 hover:bg-white/10">
          <RefreshCw className={`w-4 h-4 ${isFetching ? 'animate-spin' : ''}`} /> Refresh
        </button>
        <button onClick={() => exportCSV.mutate()} disabled={exportCSV.isPending} className="flex items-center gap-2 px-3 py-2 rounded-lg border border-cyan-500/30 bg-cyan-500/10 text-sm text-cyan-400 hover:bg-cyan-500/20 ml-auto">
          {exportCSV.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : <Download className="w-4 h-4" />}
          Export CSV
        </button>
      </div>

      {/* Bar chart */}
      {!isLoading && chartData.length > 0 && (
        <GlassCard className="p-6 space-y-4">
          <h3 className="font-semibold text-primary flex items-center gap-2"><BarChart3 className="w-5 h-5" /> Load Distribution — Conducted vs Expected Hours (This Week)</h3>
          <ResponsiveContainer width="100%" height={280}>
            <BarChart data={chartData} margin={{ top: 0, right: 0, left: -16, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" />
              <XAxis dataKey="name" tick={{ fill: '#94a3b8', fontSize: 11 }} tickLine={false} axisLine={false} />
              <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} tickLine={false} axisLine={false} />
              <RechartsTooltip contentStyle={{ background: '#0d1424', border: '1px solid rgba(255,255,255,0.1)', borderRadius: 8, fontSize: 12 }} />
              <Legend wrapperStyle={{ fontSize: 12 }} formatter={(v) => <span style={{ color: '#94a3b8' }}>{v}</span>} />
              <Bar dataKey="conducted" name="Conducted hrs" radius={[4, 4, 0, 0]}>
                {chartData.map((entry, idx) => (
                  <Cell key={idx} fill={entry.variance > 15 ? '#f59e0b' : entry.variance < -15 ? '#60a5fa' : '#10b981'} />
                ))}
              </Bar>
              <Bar dataKey="expected" name="Expected hrs" fill="rgba(255,255,255,0.1)" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </GlassCard>
      )}

      {/* Table */}
      <GlassCard className="p-0 overflow-hidden">
        {isLoading ? (
          <div className="flex items-center justify-center py-16 text-slate-400">
            <Loader2 className="w-6 h-6 animate-spin mr-2" /> Loading workload data…
          </div>
        ) : rows.length === 0 ? (
          <div className="py-16 text-center text-slate-500">
            <Users className="w-10 h-10 mx-auto mb-3 opacity-30" />
            <p className="text-sm">No workload data. Backend endpoint may not be configured.</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead>
                <tr className="border-b border-white/10">
                  <th className="px-5 py-3 text-xs font-semibold text-slate-400 uppercase">Faculty</th>
                  <th className="px-5 py-3 text-xs font-semibold text-slate-400 uppercase">Dept</th>
                  <th className="px-5 py-3 text-xs font-semibold text-slate-400 uppercase">Sessions (Week)</th>
                  <th className="px-5 py-3 text-xs font-semibold text-slate-400 uppercase">Hours Conducted</th>
                  <th className="px-5 py-3 text-xs font-semibold text-slate-400 uppercase">Expected</th>
                  <th className="px-5 py-3 text-xs font-semibold text-slate-400 uppercase">Variance</th>
                  <th className="px-5 py-3 text-xs font-semibold text-slate-400 uppercase">Subjects</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/5">
                {rows.map((row) => (
                  <tr key={row.faculty_id} className="hover:bg-white/4 transition-colors">
                    <td className="px-5 py-3">
                      <p className="font-medium text-slate-200">{row.faculty_name}</p>
                      <p className="text-xs text-slate-500">{row.faculty_id}</p>
                    </td>
                    <td className="px-5 py-3 text-slate-400 text-xs">{row.department}</td>
                    <td className="px-5 py-3">
                      <div className="flex items-center gap-1.5"><Clock className="w-3.5 h-3.5 text-slate-400" /><span className="font-mono font-semibold text-slate-200">{row.sessions_this_week}</span></div>
                    </td>
                    <td className="px-5 py-3 font-mono text-slate-200">{row.conducted_hours}h</td>
                    <td className="px-5 py-3 font-mono text-slate-400">{row.expected_weekly_hours}h</td>
                    <td className="px-5 py-3"><VarianceBadge value={row.variance_pct} /></td>
                    <td className="px-5 py-3">
                      <div className="flex flex-wrap gap-1">
                        {row.subjects.slice(0, 3).map((s) => <span key={s} className="text-xs bg-white/5 border border-white/10 px-1.5 py-0.5 rounded text-slate-400">{s}</span>)}
                        {row.subjects.length > 3 && <span className="text-xs text-slate-500">+{row.subjects.length - 3}</span>}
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
