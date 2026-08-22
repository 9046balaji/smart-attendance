import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';
import {
  BookOpen, Plus, Calendar, FileText, Loader2,
  Settings, Award, RefreshCw, AlertTriangle
} from 'lucide-react';
import toast from 'react-hot-toast';

interface CurriculumVersion {
  id: string;
  regulation_name: string;
  batch_start_year: number;
  batch_end_year: number;
  total_credits_required: number;
  applicable_departments: string[];
  regulation_pdf_url?: string;
  min_attendance_threshold: number;
  status: 'active' | 'archived' | 'draft';
}

export default function CurriculumRegistry() {
  const queryClient = useQueryClient();
  const [showAddForm, setShowAddForm] = useState(false);
  const [newReg, setNewReg] = useState({
    regulation_name: '',
    batch_start_year: new Date().getFullYear(),
    batch_end_year: new Date().getFullYear() + 4,
    total_credits_required: 160,
    min_attendance_threshold: 75,
    applicable_departments: 'CS,AI,EC,EE',
    status: 'draft' as const
  });

  const { data: versions, isLoading, isFetching, isError, error, refetch } = useQuery<CurriculumVersion[]>({
    queryKey: ['curriculum-versions'],
    queryFn: async () => {
      const res = await api.get(ENDPOINTS.CURRICULUM.VERSIONS);
      return res.data;
    }
  });

  const createMutation = useMutation({
    mutationFn: async () => {
      await api.post(ENDPOINTS.CURRICULUM.VERSIONS, {
        ...newReg,
        applicable_departments: newReg.applicable_departments.split(',').map(d => d.trim())
      });
    },
    onSuccess: () => {
      toast.success('Curriculum version registered successfully!');
      setShowAddForm(false);
      setNewReg({
        regulation_name: '',
        batch_start_year: new Date().getFullYear(),
        batch_end_year: new Date().getFullYear() + 4,
        total_credits_required: 160,
        min_attendance_threshold: 75,
        applicable_departments: 'CS,AI,EC,EE',
        status: 'draft'
      });
      queryClient.invalidateQueries({ queryKey: ['curriculum-versions'] });
    },
    onError: () => {
      toast.error('Failed to register curriculum regulation.');
    }
  });

  const rows = versions ?? [];

  return (
    <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs">
      <PageHeader
        title="Academic Curriculum & Regulations Governance"
        subtitle="Define course credit compliance rules, regulations schemas, and active batch structures"
        actions={[
          <button
            key="register"
            onClick={() => setShowAddForm(true)}
            className="px-4 py-2 text-xs font-sora font-semibold rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white hover:scale-[1.02] shadow-md cursor-pointer transition-all flex items-center gap-2"
          >
            <Plus className="w-4 h-4" />
            Register Regulation Schema
          </button>
        ]}
      />

      {/* ── 1. Hero Curriculum Banner ── */}
      <GlassCard className="py-3 px-4 sm:py-3.5 sm:px-5 relative overflow-hidden bg-gradient-to-r from-cyan-500/10 via-indigo-500/5 to-slate-100 dark:from-slate-900/90 dark:via-[#0a0f1e]/95 dark:to-slate-950/90 border border-slate-200 dark:border-white/10 shadow-md dark:shadow-xl">
        <div className="absolute -right-10 -top-10 w-36 h-36 bg-cyan-500/10 rounded-full blur-2xl pointer-events-none" />
        <div className="absolute -left-10 -bottom-10 w-36 h-36 bg-indigo-500/10 rounded-full blur-2xl pointer-events-none" />

        <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-cyan-500 to-indigo-600 p-0.5 shadow-md shadow-cyan-500/20 shrink-0">
              <div className="w-full h-full bg-white dark:bg-[#0a0f1e] rounded-[10px] flex items-center justify-center font-sora font-extrabold text-base text-cyan-600 dark:text-white">
                <BookOpen className="w-5 h-5 text-cyan-400" />
              </div>
            </div>

            <div>
              <div className="flex flex-wrap items-center gap-1.5 mb-0.5">
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-bold bg-cyan-100 dark:bg-cyan-500/20 text-cyan-700 dark:text-cyan-400 border border-cyan-300 dark:border-cyan-500/30 flex items-center gap-1">
                  <span className="w-1.5 h-1.5 rounded-full bg-cyan-400 animate-pulse" />
                  Academic Council Standards
                </span>
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-medium bg-slate-200/60 dark:bg-white/5 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-white/10 flex items-center gap-1">
                  Choice Based Credit System (CBCS)
                </span>
              </div>

              <h1 className="text-base sm:text-lg font-bold font-sora text-slate-900 dark:text-white tracking-tight leading-tight">
                Institutional Regulations & Syllabus Ledger
              </h1>
              <p className="text-[11px] sm:text-xs text-slate-600 dark:text-slate-400 mt-0.5 font-mono">
                Author graduation credit thresholds, mandatory attendance rules (R22/R18), and departmental syllabus schemas.
              </p>
            </div>
          </div>
        </div>
      </GlassCard>

      {/* ── 2. Top Metric KPI Summary Cards ── */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-6">
        <GlassCard glow="cyan" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Total Regulations</span>
            <div className="p-2 rounded-xl bg-cyan-500/20 text-cyan-400"><BookOpen className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-slate-900 dark:text-white">{rows.length}</p>
        </GlassCard>

        <GlassCard glow="green" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Active Regulations</span>
            <div className="p-2 rounded-xl bg-emerald-500/20 text-emerald-400"><Award className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-emerald-600 dark:text-[#00E896]">
            {rows.filter(r => r.status === 'active').length}
          </p>
        </GlassCard>

        <GlassCard glow="amber" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Attendance Norm</span>
            <div className="p-2 rounded-xl bg-amber-500/20 text-amber-400"><Settings className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-amber-500">75% Min</p>
        </GlassCard>

        <GlassCard glow="violet" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">B.Tech Degree Req</span>
            <div className="p-2 rounded-xl bg-indigo-500/20 text-indigo-400"><Award className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-indigo-400">160 Credits</p>
        </GlassCard>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        <div className="xl:col-span-2 space-y-6">
          <GlassCard className="p-0 overflow-hidden">
            <div className="px-5 py-4 border-b border-slate-200 dark:border-white/10 flex justify-between items-center bg-slate-100 dark:bg-white/5">
              <h3 className="font-sora font-bold text-sm text-slate-900 dark:text-white">Active Regulation Schemas</h3>
              <button
                onClick={() => queryClient.invalidateQueries({ queryKey: ['curriculum-versions'] })}
                disabled={isFetching}
                className="p-1.5 hover:bg-slate-200 dark:hover:bg-white/10 text-slate-500 dark:text-slate-400 rounded-xl transition-colors border border-slate-300 dark:border-white/10 cursor-pointer"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${isFetching ? 'animate-spin' : ''}`} />
              </button>
            </div>

            {isLoading ? (
              <div className="py-16 flex justify-center text-slate-500 font-mono text-xs">
                <Loader2 className="w-5 h-5 animate-spin mr-2 text-[#0ea5e9]" /> Auditing regulations...
              </div>
            ) : isError ? (
              <div className="py-16 text-center text-rose-500 font-mono text-xs px-6">
                <AlertTriangle className="w-10 h-10 mx-auto mb-3 opacity-60" />
                <p className="font-bold mb-1">Could not load regulation schemas</p>
                <p className="text-slate-500 mb-4">{error instanceof Error ? error.message : 'The server rejected this request.'}</p>
                <button
                  onClick={() => refetch()}
                  className="px-4 py-2 rounded-xl bg-rose-500/10 border border-rose-500/30 hover:bg-rose-500/20 transition-colors cursor-pointer"
                >
                  Retry
                </button>
              </div>
            ) : (
              <div className="divide-y divide-slate-100 dark:divide-white/5">
                {rows.map((row) => (
                  <div key={row.id} className="p-5 flex flex-col md:flex-row md:items-center justify-between gap-4 hover:bg-slate-100/50 dark:hover:bg-white/5 transition-all">
                    <div className="space-y-2">
                      <div className="flex items-center gap-3">
                        <BookOpen className="w-5 h-5 text-[#0ea5e9]" />
                        <h4 className="font-sora font-bold text-base text-slate-900 dark:text-white">{row.regulation_name}</h4>
                        <span className={`text-[10px] font-bold uppercase px-2.5 py-0.5 rounded-full ${
                          row.status === 'active' ? 'bg-emerald-500/20 text-emerald-600 dark:text-[#00E896]' :
                          row.status === 'draft' ? 'bg-amber-500/20 text-amber-500' :
                          'bg-slate-200 dark:bg-white/10 text-slate-600 dark:text-slate-300'
                        }`}>
                          {row.status}
                        </span>
                      </div>
                      
                      <div className="flex flex-wrap gap-4 text-xs font-mono text-slate-500">
                        <span className="flex items-center gap-1">
                          <Calendar className="w-3.5 h-3.5 text-[#6366f1]" />
                          Batch: {row.batch_start_year} – {row.batch_end_year}
                        </span>
                        <span className="flex items-center gap-1">
                          <Award className="w-3.5 h-3.5 text-amber-500" />
                          {row.total_credits_required} Credits Schema
                        </span>
                        <span className="flex items-center gap-1">
                          <Settings className="w-3.5 h-3.5 text-emerald-500" />
                          Attendance threshold: {row.min_attendance_threshold}%
                        </span>
                      </div>

                      <div className="flex flex-wrap gap-1 mt-2">
                        {row.applicable_departments.map(dept => (
                          <span key={dept} className="text-[10px] bg-indigo-500/15 text-indigo-600 dark:text-indigo-400 border border-indigo-500/30 px-2 py-0.5 rounded-full font-bold">
                            {dept}
                          </span>
                        ))}
                      </div>
                    </div>

                    {row.regulation_pdf_url && (
                      <a
                        href={row.regulation_pdf_url}
                        target="_blank"
                        rel="noreferrer"
                        className="px-3.5 py-2 rounded-xl border border-slate-300 dark:border-white/10 bg-slate-100 dark:bg-white/5 text-xs font-sora font-semibold text-slate-700 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-white/10 flex items-center gap-1.5 self-start md:self-center transition-colors"
                      >
                        <FileText className="w-3.5 h-3.5 text-[#0ea5e9]" />
                        Regulation PDF
                      </a>
                    )}
                  </div>
                ))}
              </div>
            )}
          </GlassCard>
        </div>

        {showAddForm && (
          <GlassCard className="p-5 space-y-4 h-fit">
            <h3 className="font-sora font-bold text-sm text-slate-900 dark:text-white">Register New Regulation Schema</h3>
            
            <div className="space-y-3 font-mono text-xs">
              <div>
                <label className="text-[11px] font-bold text-slate-500 uppercase">Regulation Name</label>
                <input
                  type="text"
                  value={newReg.regulation_name}
                  onChange={(e) => setNewReg({ ...newReg, regulation_name: e.target.value })}
                  placeholder="e.g. R25 Regulation"
                  className="w-full mt-1 bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-slate-900 dark:text-white focus:outline-none focus:border-[#0ea5e9]"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="text-[11px] font-bold text-slate-500 uppercase">Start Year</label>
                  <input
                    type="number"
                    value={newReg.batch_start_year}
                    onChange={(e) => setNewReg({ ...newReg, batch_start_year: Number(e.target.value) })}
                    className="w-full mt-1 bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-slate-900 dark:text-white focus:outline-none focus:border-[#0ea5e9]"
                  />
                </div>
                <div>
                  <label className="text-[11px] font-bold text-slate-500 uppercase">End Year</label>
                  <input
                    type="number"
                    value={newReg.batch_end_year}
                    onChange={(e) => setNewReg({ ...newReg, batch_end_year: Number(e.target.value) })}
                    className="w-full mt-1 bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-slate-900 dark:text-white focus:outline-none focus:border-[#0ea5e9]"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="text-[11px] font-bold text-slate-500 uppercase">Credits Required</label>
                  <input
                    type="number"
                    value={newReg.total_credits_required}
                    onChange={(e) => setNewReg({ ...newReg, total_credits_required: Number(e.target.value) })}
                    className="w-full mt-1 bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-slate-900 dark:text-white focus:outline-none focus:border-[#0ea5e9]"
                  />
                </div>
                <div>
                  <label className="text-[11px] font-bold text-slate-500 uppercase">Min Attendance %</label>
                  <input
                    type="number"
                    value={newReg.min_attendance_threshold}
                    onChange={(e) => setNewReg({ ...newReg, min_attendance_threshold: Number(e.target.value) })}
                    className="w-full mt-1 bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-slate-900 dark:text-white focus:outline-none focus:border-[#0ea5e9]"
                  />
                </div>
              </div>

              <div>
                <label className="text-[11px] font-bold text-slate-500 uppercase">Applicable Departments</label>
                <input
                  type="text"
                  value={newReg.applicable_departments}
                  onChange={(e) => setNewReg({ ...newReg, applicable_departments: e.target.value })}
                  placeholder="e.g. CS,AI,EC,EE"
                  className="w-full mt-1 bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-slate-900 dark:text-white focus:outline-none focus:border-[#0ea5e9]"
                />
                <span className="text-[10px] text-slate-500 mt-1 block">Comma-separated uppercase codes</span>
              </div>

              <div className="flex gap-3 pt-2">
                <button
                  onClick={() => setShowAddForm(false)}
                  className="flex-1 py-2 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 text-xs font-sora text-slate-700 dark:text-slate-300 cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  onClick={() => createMutation.mutate()}
                  disabled={createMutation.isPending || !newReg.regulation_name.trim()}
                  className="flex-1 py-2 rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white font-sora font-semibold text-xs cursor-pointer shadow-md disabled:opacity-50"
                >
                  {createMutation.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Register'}
                </button>
              </div>
            </div>
          </GlassCard>
        )}
      </div>
    </div>
  );
}
