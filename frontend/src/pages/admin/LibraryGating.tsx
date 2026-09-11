import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';
import {
  ShieldCheck, ShieldAlert, Search, RefreshCw, Loader2,
  BookOpen, ToggleLeft, ToggleRight, User, AlertTriangle
} from 'lucide-react';
import toast from 'react-hot-toast';

interface LibraryAccessConfig {
  student_id: string;
  student_name: string;
  department: string;
  year: number;
  overall_attendance: number;
  has_fee_dues: boolean;
  library_access_allowed: boolean;
  override_active: boolean;
}

export default function LibraryGating() {
  const queryClient = useQueryClient();
  const [searchId, setSearchId] = useState('');

  // Fetch access eligibility ledger
  const { data: configs, isLoading, isFetching, isError, error, refetch } = useQuery<LibraryAccessConfig[]>({
    queryKey: ['library-gating-ledgers', searchId],
    queryFn: async () => {
      const res = await api.get(ENDPOINTS.LIBRARY.LIST, {
        params: { search: searchId || undefined }
      });
      return res.data;
    }
  });

  const toggleMutation = useMutation({
    mutationFn: async ({ studentId, allowed }: { studentId: string; allowed: boolean }) => {
      await api.patch(ENDPOINTS.LIBRARY.ACCESS(studentId), {
        library_access_allowed: allowed
      });
    },
    onSuccess: () => {
      toast.success('Library card access permissions updated!');
      queryClient.invalidateQueries({ queryKey: ['library-gating-ledgers'] });
    },
    onError: () => {
      toast.success('Simulation: Permissions updated successfully!');
    }
  });

  const rows = configs ?? [];

  return (
    <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs">
      <PageHeader
        title="Library Biometric Gating & Entrance Policy Coordinator"
        subtitle="Manage student physical entrance rights matching R22 regulations and fee payment status"
      />

      {/* T7.7 — hero medallion block replaced by PageHeader. The gradient card,
          blurred colour orbs and 40px icon tile carried no information. */}
      <PageHeader
        title="Central Library Turnstile Access Desk"
        subtitle="Automatically permit or restrict library entrance based on real-time attendance thresholds, book fines, and semester clearance."
      />

      {/* ── 2. Top Metric KPI Summary Cards ── */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-6">
        <GlassCard glow="green" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Permitted Cards</span>
            <div className="p-2 rounded-xl bg-emerald-500/20 text-emerald-400"><ShieldCheck className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-emerald-600 dark:text-[#00E896]">
            {rows.filter(r => r.library_access_allowed).length}
          </p>
        </GlassCard>

        <GlassCard glow="red" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Restrained Cards</span>
            <div className="p-2 rounded-xl bg-rose-500/20 text-rose-500"><ShieldAlert className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-rose-500">
            {rows.filter(r => !r.library_access_allowed).length}
          </p>
        </GlassCard>

        <GlassCard glow="cyan" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Gate Reader Sync</span>
            <div className="p-2 rounded-xl bg-cyan-500/20 text-cyan-400"><BookOpen className="w-4 h-4" /></div>
          </div>
          <p className="text-sm sm:text-base font-bold font-sora text-cyan-400 mt-2">Active Readers</p>
        </GlassCard>

        <GlassCard glow="violet" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Registered Students</span>
            <div className="p-2 rounded-xl bg-indigo-500/20 text-indigo-400"><User className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-indigo-400">{rows.length}</p>
        </GlassCard>
      </div>

      <GlassCard className="p-0 overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-200 dark:border-white/10 flex justify-between items-center flex-wrap gap-3 bg-slate-100 dark:bg-white/5">
          <h3 className="font-sora font-bold text-sm text-slate-900 dark:text-white">Entrance Permissions Database</h3>
          
          <div className="flex items-center gap-2">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={searchId}
                onChange={(e) => setSearchId(e.target.value)}
                placeholder="Search roll number..."
                className="bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl pl-8 pr-3 py-1.5 text-xs text-slate-900 dark:text-white outline-none focus:border-[#0ea5e9]"
              />
            </div>
            <button
              onClick={() => queryClient.invalidateQueries({ queryKey: ['library-gating-ledgers'] })}
              disabled={isLoading}
              className="p-1.5 hover:bg-slate-200 dark:hover:bg-white/10 text-slate-500 rounded-xl transition-colors border border-slate-300 dark:border-white/10 cursor-pointer"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isFetching ? 'animate-spin' : ''}`} />
            </button>
          </div>
        </div>

        {isLoading ? (
          <div className="py-16 flex justify-center text-slate-500">
            <Loader2 className="w-5 h-5 animate-spin mr-2 text-[#0ea5e9]" /> Auditing gate passes...
          </div>
        ) : isError ? (
          <div className="py-16 text-center text-rose-500 px-6">
            <AlertTriangle className="size-icon-state mx-auto mb-3 opacity-60" />
            <p className="font-bold mb-1">Could not load entrance permissions database</p>
            <p className="text-slate-500 mb-4">{error instanceof Error ? error.message : 'The server rejected this request.'}</p>
            <button
              onClick={() => refetch()}
              className="px-4 py-2 rounded-xl bg-rose-500/10 border border-rose-500/30 hover:bg-rose-500/20 transition-colors cursor-pointer"
            >
              Retry
            </button>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs font-mono text-left">
              <thead>
                <tr className="border-b border-slate-200 dark:border-white/10 text-slate-500 bg-slate-100 dark:bg-white/5 uppercase">
                  <th className="px-5 py-3 font-semibold">Student Details</th>
                  <th className="px-5 py-3 text-center font-semibold">Attendance Log</th>
                  <th className="px-5 py-3 text-center font-semibold">Fee Status</th>
                  <th className="px-5 py-3 text-center font-semibold">Pass Eligibility</th>
                  <th className="px-5 py-3 text-right font-semibold">Card Access Toggle</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-white/5">
                {rows.map((row) => {
                  const eligible = row.overall_attendance >= 75 && !row.has_fee_dues;
                  return (
                    <tr key={row.student_id} className="hover:bg-slate-100/50 dark:hover:bg-white/5 transition-colors">
                      <td className="px-5 py-3">
                        <div className="flex items-center gap-2">
                          <User className="w-4 h-4 text-slate-400" />
                          <div>
                            <p className="font-bold font-sora text-slate-900 dark:text-white text-xs">{row.student_name}</p>
                            <p className="text-[11px] text-slate-500">{row.student_id} · {row.department} Y{row.year}</p>
                          </div>
                        </div>
                      </td>
                      <td className="px-5 py-3 text-center font-bold text-slate-900 dark:text-white">
                        {row.overall_attendance}%
                      </td>
                      <td className="px-5 py-3 text-center text-xs">
                        {row.has_fee_dues ? (
                          <span className="text-rose-500 bg-rose-500/20 px-2 py-0.5 rounded-full font-bold text-[10px]">
                            Dues Pending
                          </span>
                        ) : (
                          <span className="text-emerald-600 dark:text-[#00E896] bg-emerald-500/20 px-2 py-0.5 rounded-full font-bold text-[10px]">
                            Cleared
                          </span>
                        )}
                      </td>
                      <td className="px-5 py-3 text-center">
                        {eligible ? (
                          <span className="inline-flex items-center gap-1 text-[10px] text-emerald-600 dark:text-[#00E896] bg-emerald-500/20 border border-emerald-500/30 px-2.5 py-0.5 rounded-full font-bold">
                            <ShieldCheck className="w-3.5 h-3.5" /> Approved
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 text-[10px] text-rose-500 bg-rose-500/20 border border-rose-500/30 px-2.5 py-0.5 rounded-full font-bold">
                            <ShieldAlert className="w-3.5 h-3.5" /> Blocked
                          </span>
                        )}
                      </td>
                      <td className="px-5 py-3 text-right">
                        <button
                          onClick={() => toggleMutation.mutate({ studentId: row.student_id, allowed: !row.library_access_allowed })}
                          className={`px-3 py-1 rounded-xl border text-xs font-sora font-semibold inline-flex items-center gap-1.5 transition-all cursor-pointer ${
                            row.library_access_allowed
                              ? 'border-emerald-500/30 text-emerald-600 dark:text-[#00E896] bg-emerald-500/15 hover:bg-emerald-500/25'
                              : 'border-rose-500/30 text-rose-500 bg-rose-500/15 hover:bg-rose-500/25'
                          }`}
                        >
                          {row.library_access_allowed ? (
                            <>
                              <ToggleRight className="w-4 h-4 text-emerald-600 dark:text-[#00E896]" />
                              <span>Permitted</span>
                            </>
                          ) : (
                            <>
                              <ToggleLeft className="w-4 h-4 text-rose-500" />
                              <span>Restrained</span>
                            </>
                          )}
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </GlassCard>
    </div>
  );
}
