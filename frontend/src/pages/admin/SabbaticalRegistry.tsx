import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';
import {
  Plus, Loader2, RefreshCw, Search, ShieldAlert, CheckCircle2, AlertTriangle
} from 'lucide-react';
import toast from 'react-hot-toast';

interface StudentSabbatical {
  id: string;
  student_id: string;
  student_name: string;
  department: string;
  year: number;
  dropped_semester: string;
  reason: string;
  approved_by: string;
  effective_date: string;
  status: 'active' | 'completed' | 'revoked';
}

interface StudentCreditLedger {
  student_id: string;
  student_name: string;
  total_credits_earned: number;
  credits_vfstr: number;
  credits_transferred: number;
  institutes_transferred_from?: string;
  credit_compliance_check: boolean;
}

export default function SabbaticalRegistry() {
  const queryClient = useQueryClient();
  const [searchId, setSearchId] = useState('');
  const [showAddForm, setShowAddForm] = useState(false);
  const [newSabbatical, setNewSabbatical] = useState({
    student_id: '',
    dropped_semester: 'ODD 2024',
    reason: 'Medical Treatment / Recovery',
    status: 'active' as const
  });

  const {
    data: ledger, isLoading: ledgerLoading, isFetching: ledgerFetching,
    isError: ledgerError, error: ledgerErrorObj, refetch: refetchLedger
  } = useQuery<StudentCreditLedger[]>({
    queryKey: ['student-credit-compliance', searchId],
    queryFn: async () => {
      const res = await api.get(ENDPOINTS.SABBATICAL.CREDIT_LEDGER(searchId || 'all'));
      return res.data;
    }
  });

  const {
    data: drops, isLoading: dropsLoading, isError: dropsError, error: dropsErrorObj, refetch: refetchDrops
  } = useQuery<StudentSabbatical[]>({
    queryKey: ['student-sabbaticals'],
    queryFn: async () => {
      const res = await api.get(ENDPOINTS.SABBATICAL.LIST('all'));
      return res.data;
    }
  });

  const dropMutation = useMutation({
    mutationFn: async () => {
      await api.post(ENDPOINTS.SABBATICAL.CREATE(newSabbatical.student_id), {
        dropped_semester: newSabbatical.dropped_semester,
        reason: newSabbatical.reason,
        status: newSabbatical.status
      });
    },
    onSuccess: () => {
      toast.success('Semester-DROP successfully registered!');
      setShowAddForm(false);
      setNewSabbatical({
        student_id: '',
        dropped_semester: 'ODD 2024',
        reason: 'Medical Treatment / Recovery',
        status: 'active'
      });
      queryClient.invalidateQueries({ queryKey: ['student-sabbaticals'] });
    },
    onError: () => {
      toast.error('Failed to register Semester-DROP.');
    }
  });

  const creditRows = ledger ?? [];
  const dropRows = drops ?? [];

  return (
    <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs">
      <PageHeader
        title="Student Sabbatical & Semester-DROP Governance"
        subtitle="Manage academic leaves of absence, startup incubations, and inter-university credit transfer compliance"
        actions={[
          <button
            key="add-drop"
            onClick={() => setShowAddForm(true)}
            className="px-4 py-2 text-xs font-sora font-semibold rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white hover:scale-[1.02] shadow-md cursor-pointer transition-all flex items-center gap-2"
          >
            <Plus className="w-4 h-4" />
            Register Semester DROP
          </button>
        ]}
      />

      {/* ── 1. Hero Sabbatical Banner ── */}
      <GlassCard className="py-3 px-4 sm:py-3.5 sm:px-5 relative overflow-hidden bg-gradient-to-r from-cyan-500/10 via-indigo-500/5 to-slate-100 dark:from-slate-900/90 dark:via-[#0a0f1e]/95 dark:to-slate-950/90 border border-slate-200 dark:border-white/10 shadow-md dark:shadow-xl">
        <div className="absolute -right-10 -top-10 w-36 h-36 bg-cyan-500/10 rounded-full blur-2xl pointer-events-none" />
        <div className="absolute -left-10 -bottom-10 w-36 h-36 bg-indigo-500/10 rounded-full blur-2xl pointer-events-none" />

        <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-cyan-500 to-indigo-600 p-0.5 shadow-md shadow-cyan-500/20 shrink-0">
              <div className="w-full h-full bg-white dark:bg-[#0a0f1e] rounded-[10px] flex items-center justify-center font-sora font-extrabold text-base text-cyan-600 dark:text-white">
                <ShieldAlert className="w-5 h-5 text-cyan-400" />
              </div>
            </div>

            <div>
              <div className="flex flex-wrap items-center gap-1.5 mb-0.5">
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-bold bg-cyan-100 dark:bg-cyan-500/20 text-cyan-700 dark:text-cyan-400 border border-cyan-300 dark:border-cyan-500/30 flex items-center gap-1">
                  <span className="w-1.5 h-1.5 rounded-full bg-cyan-400 animate-pulse" />
                  Dean Academics Authorization Active
                </span>
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-medium bg-slate-200/60 dark:bg-white/5 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-white/10 flex items-center gap-1">
                  50% In-House Credits Rule Enforced
                </span>
              </div>

              <h1 className="text-base sm:text-lg font-bold font-sora text-slate-900 dark:text-white tracking-tight leading-tight">
                Academic Sabbatical & Credit Integrity Desk
              </h1>
              <p className="text-[11px] sm:text-xs text-slate-600 dark:text-slate-400 mt-0.5 font-mono">
                Log authorized semester withdrawals, medical breaks, and audit transferred academic credits against university residency rules.
              </p>
            </div>
          </div>
        </div>
      </GlassCard>

      {/* ── 2. Top Metric KPI Summary Cards ── */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-6">
        <GlassCard glow="cyan" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Total Audited</span>
            <div className="p-2 rounded-xl bg-cyan-500/20 text-cyan-400"><Search className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-slate-900 dark:text-white">{creditRows.length}</p>
        </GlassCard>

        <GlassCard glow="amber" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Active Sabbaticals</span>
            <div className="p-2 rounded-xl bg-amber-500/20 text-amber-400"><ShieldAlert className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-amber-500">{dropRows.length}</p>
        </GlassCard>

        <GlassCard glow="green" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Compliant Transfers</span>
            <div className="p-2 rounded-xl bg-emerald-500/20 text-emerald-400"><CheckCircle2 className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-emerald-600 dark:text-[#00E896]">
            {creditRows.filter(c => c.credit_compliance_check).length}
          </p>
        </GlassCard>

        <GlassCard glow="red" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Policy Violations</span>
            <div className="p-2 rounded-xl bg-rose-500/20 text-rose-500"><ShieldAlert className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-rose-500">
            {creditRows.filter(c => !c.credit_compliance_check).length}
          </p>
        </GlassCard>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        <div className="xl:col-span-2 space-y-6">
          <GlassCard className="p-0 overflow-hidden">
            <div className="px-5 py-4 border-b border-slate-200 dark:border-white/10 flex justify-between items-center flex-wrap gap-3 bg-slate-100 dark:bg-white/5">
              <h3 className="font-sora font-bold text-sm text-slate-900 dark:text-white">VFSTR Credit Compliance Audit Ledger</h3>
              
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
                  onClick={() => queryClient.invalidateQueries({ queryKey: ['student-credit-compliance'] })}
                  disabled={ledgerFetching}
                  className="p-1.5 hover:bg-slate-200 dark:hover:bg-white/10 text-slate-500 rounded-xl transition-colors border border-slate-300 dark:border-white/10 cursor-pointer"
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${ledgerFetching ? 'animate-spin' : ''}`} />
                </button>
              </div>
            </div>

            {ledgerLoading ? (
              <div className="py-16 flex justify-center text-slate-500">
                <Loader2 className="w-5 h-5 animate-spin mr-2 text-[#0ea5e9]" /> Auditing credits...
              </div>
            ) : ledgerError ? (
              <div className="py-16 text-center text-rose-500 px-6">
                <AlertTriangle className="w-10 h-10 mx-auto mb-3 opacity-60" />
                <p className="font-bold mb-1">Could not load credit compliance ledger</p>
                <p className="text-slate-500 mb-4">{ledgerErrorObj instanceof Error ? ledgerErrorObj.message : 'The server rejected this request.'}</p>
                <button
                  onClick={() => refetchLedger()}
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
                      <th className="px-5 py-3 font-semibold">Student</th>
                      <th className="px-5 py-3 text-center font-semibold">Total Credits</th>
                      <th className="px-5 py-3 text-center font-semibold">VFSTR Credits</th>
                      <th className="px-5 py-3 text-center font-semibold">Transferred Credits</th>
                      <th className="px-5 py-3 text-center font-semibold">Compliance Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-white/5">
                    {creditRows.map((row) => (
                      <tr key={row.student_id} className="hover:bg-slate-100/50 dark:hover:bg-white/5 transition-colors">
                        <td className="px-5 py-3">
                          <p className="font-bold font-sora text-slate-900 dark:text-white text-xs">{row.student_name}</p>
                          <p className="text-[11px] text-slate-500">{row.student_id} {row.institutes_transferred_from ? `· Transferred from ${row.institutes_transferred_from}` : ''}</p>
                        </td>
                        <td className="px-5 py-3 text-center font-bold text-slate-900 dark:text-white">{row.total_credits_earned}</td>
                        <td className="px-5 py-3 text-center text-slate-500">{row.credits_vfstr}</td>
                        <td className="px-5 py-3 text-center text-slate-500">{row.credits_transferred}</td>
                        <td className="px-5 py-3 text-center">
                          {row.credit_compliance_check ? (
                            <span className="inline-flex items-center gap-1 text-[10px] text-emerald-600 dark:text-[#00E896] bg-emerald-500/20 border border-emerald-500/30 px-2.5 py-0.5 rounded-full font-bold">
                              <CheckCircle2 className="w-3.5 h-3.5" /> Approved (&gt;=50% VFSTR)
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1 text-[10px] text-rose-500 bg-rose-500/20 border border-rose-500/30 px-2.5 py-0.5 rounded-full font-bold">
                              <ShieldAlert className="w-3.5 h-3.5" /> High Transfer Risk
                            </span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </GlassCard>

          <GlassCard className="p-0 overflow-hidden">
            <div className="px-5 py-4 border-b border-slate-200 dark:border-white/10 bg-slate-100 dark:bg-white/5">
              <h3 className="font-sora font-bold text-sm text-slate-900 dark:text-white">Registered Semester DROP & Suspensions Log</h3>
            </div>

            {dropsLoading ? (
              <div className="py-8 flex justify-center text-slate-500">
                <Loader2 className="w-5 h-5 animate-spin mr-2 text-[#0ea5e9]" /> Loading drops ledger...
              </div>
            ) : dropsError ? (
              <div className="py-16 text-center text-rose-500 px-6">
                <AlertTriangle className="w-10 h-10 mx-auto mb-3 opacity-60" />
                <p className="font-bold mb-1">Could not load Semester-DROP register</p>
                <p className="text-slate-500 mb-4">{dropsErrorObj instanceof Error ? dropsErrorObj.message : 'The server rejected this request.'}</p>
                <button
                  onClick={() => refetchDrops()}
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
                      <th className="px-5 py-3 font-semibold">Student</th>
                      <th className="px-5 py-3 font-semibold">Suspended Semester</th>
                      <th className="px-5 py-3 font-semibold">Reason / Details</th>
                      <th className="px-5 py-3 font-semibold">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-white/5">
                    {dropRows.map((row) => (
                      <tr key={row.id} className="hover:bg-slate-100/50 dark:hover:bg-white/5 transition-colors">
                        <td className="px-5 py-3">
                          <p className="font-bold font-sora text-slate-900 dark:text-white text-xs">{row.student_name}</p>
                          <p className="text-[11px] text-slate-500">{row.student_id} · {row.department} Y{row.year}</p>
                        </td>
                        <td className="px-5 py-3">
                          <p className="text-slate-900 dark:text-white font-bold">{row.dropped_semester}</p>
                          <p className="text-[10px] text-slate-500">Date: {row.effective_date}</p>
                        </td>
                        <td className="px-5 py-3">
                          <p className="text-slate-900 dark:text-white font-semibold">{row.reason}</p>
                          <p className="text-[10px] text-slate-500">Approved by: {row.approved_by}</p>
                        </td>
                        <td className="px-5 py-3">
                          <span className={`text-[10px] uppercase font-bold tracking-wider px-2 py-0.5 rounded-full ${
                            row.status === 'active' ? 'bg-amber-500/20 text-amber-500 border border-amber-500/30' :
                            row.status === 'completed' ? 'bg-emerald-500/20 text-emerald-600 dark:text-[#00E896]' :
                            'bg-slate-200 dark:bg-white/10 text-slate-500'
                          }`}>
                            {row.status}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </GlassCard>
        </div>

        {showAddForm && (
          <GlassCard className="p-5 space-y-4 font-mono text-xs h-fit">
            <h3 className="font-sora font-bold text-sm text-slate-900 dark:text-white">Register Semester DROP</h3>
            
            <div className="space-y-3">
              <div>
                <label className="text-[11px] font-bold text-slate-500 uppercase">Student Roll Number</label>
                <input
                  type="text"
                  value={newSabbatical.student_id}
                  onChange={(e) => setNewSabbatical({ ...newSabbatical, student_id: e.target.value })}
                  placeholder="e.g. 221FA04001"
                  className="w-full mt-1 bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-slate-900 dark:text-white focus:outline-none focus:border-[#0ea5e9]"
                />
              </div>

              <div>
                <label className="text-[11px] font-bold text-slate-500 uppercase">Target DROP Semester</label>
                <select
                  value={newSabbatical.dropped_semester}
                  onChange={(e) => setNewSabbatical({ ...newSabbatical, dropped_semester: e.target.value })}
                  className="w-full mt-1 bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-slate-900 dark:text-white focus:outline-none cursor-pointer"
                >
                  <option value="ODD 2024" className="bg-white dark:bg-slate-900">Odd Semester 2024</option>
                  <option value="EVEN 2024" className="bg-white dark:bg-slate-900">Even Semester 2024</option>
                  <option value="ODD 2025" className="bg-white dark:bg-slate-900">Odd Semester 2025</option>
                  <option value="EVEN 2025" className="bg-white dark:bg-slate-900">Even Semester 2025</option>
                </select>
              </div>

              <div>
                <label className="text-[11px] font-bold text-slate-500 uppercase">Reason / Rationale</label>
                <textarea
                  rows={3}
                  value={newSabbatical.reason}
                  onChange={(e) => setNewSabbatical({ ...newSabbatical, reason: e.target.value })}
                  placeholder="e.g. Health suspension / medical leave..."
                  className="w-full mt-1 bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-slate-900 dark:text-white focus:outline-none focus:border-[#0ea5e9] resize-none"
                />
              </div>

              <div className="flex gap-3 pt-2 font-sora">
                <button
                  onClick={() => setShowAddForm(false)}
                  className="flex-1 py-2 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 text-xs text-slate-700 dark:text-slate-300 cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  onClick={() => dropMutation.mutate()}
                  disabled={dropMutation.isPending || !newSabbatical.student_id.trim()}
                  className="flex-1 py-2 rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white font-semibold text-xs disabled:opacity-50 cursor-pointer shadow-md"
                >
                  {dropMutation.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Register DROP'}
                </button>
              </div>
            </div>
          </GlassCard>
        )}
      </div>
    </div>
  );
}
