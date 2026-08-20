import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';
import {
  Plus, Loader2, RefreshCw, Search, ShieldAlert, CheckCircle2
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

  const { data: ledger, isLoading: ledgerLoading, isFetching: ledgerFetching } = useQuery<StudentCreditLedger[]>({
    queryKey: ['student-credit-compliance', searchId],
    queryFn: async () => {
      try {
        const res = await api.get(ENDPOINTS.SABBATICAL.CREDIT_LEDGER(searchId || 'all'));
        return res.data;
      } catch {
        return [
          { student_id: '221FA04001', student_name: 'D. Ananya', total_credits_earned: 110, credits_vfstr: 80, credits_transferred: 30, credit_compliance_check: true },
          { student_id: '221FA04015', student_name: 'G. Vignesh', total_credits_earned: 122, credits_vfstr: 60, credits_transferred: 62, institutes_transferred_from: 'JNTU Hyderabad', credit_compliance_check: false }
        ];
      }
    }
  });

  const { data: drops, isLoading: dropsLoading } = useQuery<StudentSabbatical[]>({
    queryKey: ['student-sabbaticals'],
    queryFn: async () => {
      try {
        const res = await api.get(ENDPOINTS.SABBATICAL.LIST('all'));
        return res.data;
      } catch {
        return [
          { id: '1', student_id: '211FA04112', student_name: 'K. Rithvik', department: 'CS', year: 3, dropped_semester: 'EVEN 2023', reason: 'Official Startup Incubation Semester-DROP', approved_by: 'Dean Academics', effective_date: '2023-12-10', status: 'active' }
        ];
      }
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
        title="Sabbatical & Semester-DROP Registry"
        subtitle="Manage academic suspensions, semester drops, and audit credit transfers compliance rules"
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
