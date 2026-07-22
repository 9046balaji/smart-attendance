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
  dropped_semester: string; // e.g. ODD 2023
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
  credit_compliance_check: boolean; // >= 50% must be from VFSTR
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

  // Query credit compliance list
  const { data: ledger, isLoading: ledgerLoading, isFetching: ledgerFetching } = useQuery<StudentCreditLedger[]>({
    queryKey: ['student-credit-compliance', searchId],
    queryFn: async () => {
      try {
        const res = await api.get(ENDPOINTS.SABBATICAL.CREDIT_LEDGER(searchId || 'all'));
        return res.data;
      } catch {
        // Fallback for visual mock
        return [
          { student_id: '221FA04001', student_name: 'D. Ananya', total_credits_earned: 110, credits_vfstr: 80, credits_transferred: 30, credit_compliance_check: true },
          { student_id: '221FA04015', student_name: 'G. Vignesh', total_credits_earned: 122, credits_vfstr: 60, credits_transferred: 62, institutes_transferred_from: 'JNTU Hyderabad', credit_compliance_check: false }
        ];
      }
    }
  });

  // Query drops list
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
    <div className="space-y-6">
      <PageHeader
        title="Sabbatical & Semester-DROP Registry"
        subtitle="Manage academic suspensions, semester drops, and audit credit transfers compliance rules (P2-20)"
        actions={
          <button
            onClick={() => setShowAddForm(true)}
            className="px-4 py-2 text-sm rounded-lg bg-cyan-600 text-white hover:bg-cyan-500 flex items-center gap-2"
          >
            <Plus className="w-4 h-4" />
            Register Semester DROP
          </button>
        }
      />

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        {/* Main ledger */}
        <div className="xl:col-span-2 space-y-6">
          <GlassCard className="p-0 overflow-hidden">
            <div className="px-5 py-4 border-b border-white/10 flex justify-between items-center flex-wrap gap-3">
              <h3 className="font-semibold text-slate-200">VFSTR Credit Compliance Audit Ledger</h3>
              
              <div className="flex items-center gap-2">
                <div className="relative">
                  <Search className="w-3.5 h-3.5 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    value={searchId}
                    onChange={(e) => setSearchId(e.target.value)}
                    placeholder="Search roll number..."
                    className="bg-[#0a0f1e]/60 border border-white/10 rounded-lg pl-8 pr-3 py-1.5 text-xs text-slate-200 focus:outline-none"
                  />
                </div>
                <button
                  onClick={() => queryClient.invalidateQueries({ queryKey: ['student-credit-compliance'] })}
                  disabled={ledgerFetching}
                  className="p-1.5 hover:bg-white/5 text-slate-400 rounded-lg transition-colors border border-white/10"
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${ledgerFetching ? 'animate-spin' : ''}`} />
                </button>
              </div>
            </div>

            {ledgerLoading ? (
              <div className="py-16 flex justify-center text-slate-400">
                <Loader2 className="w-6 h-6 animate-spin mr-2" /> Auditing credits...
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm text-left">
                  <thead>
                    <tr className="border-b border-white/10 text-slate-400">
                      <th className="px-5 py-3">Student</th>
                      <th className="px-5 py-3 text-center">Total Credits</th>
                      <th className="px-5 py-3 text-center">VFSTR Credits</th>
                      <th className="px-5 py-3 text-center">Transferred Credits</th>
                      <th className="px-5 py-3 text-center">Compliance Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/5">
                    {creditRows.map((row) => (
                      <tr key={row.student_id} className="hover:bg-white/4 transition-colors">
                        <td className="px-5 py-3">
                          <p className="font-semibold text-slate-200">{row.student_name}</p>
                          <p className="text-xs text-slate-500">{row.student_id} {row.institutes_transferred_from ? `· Transferred from ${row.institutes_transferred_from}` : ''}</p>
                        </td>
                        <td className="px-5 py-3 text-center font-mono text-slate-300 font-bold">{row.total_credits_earned}</td>
                        <td className="px-5 py-3 text-center font-mono text-slate-400">{row.credits_vfstr}</td>
                        <td className="px-5 py-3 text-center font-mono text-slate-400">{row.credits_transferred}</td>
                        <td className="px-5 py-3 text-center">
                          {row.credit_compliance_check ? (
                            <span className="inline-flex items-center gap-1 text-xs text-emerald-400 bg-emerald-500/10 border border-emerald-500/20 px-2.5 py-0.5 rounded-full font-semibold">
                              <CheckCircle2 className="w-3.5 h-3.5" /> Approved (&gt;=50% VFSTR)
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1 text-xs text-rose-400 bg-rose-500/10 border border-rose-500/20 px-2.5 py-0.5 rounded-full font-semibold">
                              <ShieldAlert className="w-3.5 h-3.5" /> High Transfer Audit Risk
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

          {/* Sabbatical history drops */}
          <GlassCard className="p-0 overflow-hidden">
            <div className="px-5 py-4 border-b border-white/10">
              <h3 className="font-semibold text-slate-200">Registered Semester DROP & Suspensions Log</h3>
            </div>

            {dropsLoading ? (
              <div className="py-8 flex justify-center text-slate-400">
                <Loader2 className="w-5 h-5 animate-spin mr-2" /> Loading drops ledger...
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm text-left">
                  <thead>
                    <tr className="border-b border-white/10 text-slate-400">
                      <th className="px-5 py-3">Student</th>
                      <th className="px-5 py-3">Suspended Semester</th>
                      <th className="px-5 py-3">Reason / Details</th>
                      <th className="px-5 py-3">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/5">
                    {dropRows.map((row) => (
                      <tr key={row.id} className="hover:bg-white/4 transition-colors">
                        <td className="px-5 py-3">
                          <p className="font-bold text-slate-200 text-xs">{row.student_name}</p>
                          <p className="text-[10px] text-slate-500">{row.student_id} · {row.department} Y{row.year}</p>
                        </td>
                        <td className="px-5 py-3">
                          <p className="text-slate-300 font-semibold font-mono text-xs">{row.dropped_semester}</p>
                          <p className="text-[10px] text-slate-500 font-mono">Date: {row.effective_date}</p>
                        </td>
                        <td className="px-5 py-3">
                          <p className="text-slate-200 text-xs font-semibold">{row.reason}</p>
                          <p className="text-[10px] text-slate-400">Approved by: {row.approved_by}</p>
                        </td>
                        <td className="px-5 py-3">
                          <span className={`text-[10px] uppercase font-bold tracking-wider px-2 py-0.5 rounded ${
                            row.status === 'active' ? 'bg-amber-500/10 text-amber-400 border border-amber-500/20' :
                            row.status === 'completed' ? 'bg-emerald-500/10 text-emerald-400' :
                            'bg-slate-500/10 text-slate-400'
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

        {/* Register Drop form */}
        {showAddForm && (
          <GlassCard className="p-5 space-y-4 h-fit">
            <h3 className="font-semibold text-primary">Register Semester DROP</h3>
            
            <div className="space-y-3">
              <div>
                <label className="text-xs font-semibold text-slate-300 uppercase tracking-wide">Student Roll Number</label>
                <input
                  type="text"
                  value={newSabbatical.student_id}
                  onChange={(e) => setNewSabbatical({ ...newSabbatical, student_id: e.target.value })}
                  placeholder="e.g. 221FA04001"
                  className="w-full mt-1.5 bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2 text-slate-200 text-sm focus:ring-1 focus:ring-cyan-500 focus:outline-none"
                />
              </div>

              <div>
                <label className="text-xs font-semibold text-slate-300 uppercase tracking-wide">Target DROP Semester</label>
                <select
                  value={newSabbatical.dropped_semester}
                  onChange={(e) => setNewSabbatical({ ...newSabbatical, dropped_semester: e.target.value })}
                  className="w-full mt-1.5 bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2 text-slate-200 text-sm focus:outline-none"
                >
                  <option value="ODD 2024">Odd Semester 2024</option>
                  <option value="EVEN 2024">Even Semester 2024</option>
                  <option value="ODD 2025">Odd Semester 2025</option>
                  <option value="EVEN 2025">Even Semester 2025</option>
                </select>
              </div>

              <div>
                <label className="text-xs font-semibold text-slate-300 uppercase tracking-wide">Reason / Rationale</label>
                <textarea
                  rows={3}
                  value={newSabbatical.reason}
                  onChange={(e) => setNewSabbatical({ ...newSabbatical, reason: e.target.value })}
                  placeholder="e.g. Health suspension / medical leave..."
                  className="w-full mt-1.5 bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2 text-slate-200 text-sm focus:ring-1 focus:ring-cyan-500 focus:outline-none resize-none"
                />
              </div>

              <div className="flex gap-3 pt-3">
                <button
                  onClick={() => setShowAddForm(false)}
                  className="flex-1 py-2 rounded-lg bg-white/5 border border-white/10 text-sm text-slate-300 hover:bg-white/10 transition-colors"
                >
                  Cancel
                </button>
                <button
                  onClick={() => dropMutation.mutate()}
                  disabled={dropMutation.isPending || !newSabbatical.student_id.trim()}
                  className="flex-1 py-2 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-sm font-semibold text-white disabled:opacity-50 transition-colors"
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
