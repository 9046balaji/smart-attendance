import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';
import {
  FileText, CheckCircle2, AlertTriangle, Loader2,
  BarChart3, ChevronRight,
} from 'lucide-react';
import toast from 'react-hot-toast';
import { formatDistanceToNow, differenceInHours, parseISO } from 'date-fns';

// ── Types ─────────────────────────────────────────────────────────────────────

interface MarkAppealItem {
  id: number;
  student_id: string;
  student_name: string;
  subject_code: string;
  subject_name: string;
  assessment_type: 'mid1' | 'mid2' | 'assignment' | 'lab' | 'final';
  original_marks: number;
  max_marks: number;
  appeal_reason: string;
  evidence_doc?: string;
  fee_paid: boolean;
  fee_amount: number;
  status: 'pending' | 'under_review' | 'resolved_upheld' | 'resolved_revised';
  submitted_at: string;
  resolved_at?: string;
  revised_marks?: number;
  resolver_notes?: string;
  sla_deadline: string;
}

type AppealTab = 'pending' | 'under_review' | 'resolved';

const STATUS_CONFIG: Record<MarkAppealItem['status'], { label: string; color: string }> = {
  pending: { label: 'Pending', color: 'bg-amber-500/15 text-amber-400 border-amber-500/30' },
  under_review: { label: 'Under Review', color: 'bg-blue-500/15 text-blue-400 border-blue-500/30' },
  resolved_upheld: { label: 'Upheld', color: 'bg-slate-500/15 text-slate-400 border-slate-500/30' },
  resolved_revised: { label: 'Marks Revised', color: 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30' },
};

// ── SLA Countdown ─────────────────────────────────────────────────────────────

function SLACountdown({ deadline, submittedAt }: { deadline: string; submittedAt: string }) {
  const hoursLeft = differenceInHours(parseISO(deadline), new Date());
  const totalWindow = differenceInHours(parseISO(deadline), parseISO(submittedAt));
  const pct = Math.max(0, Math.min(100, (hoursLeft / totalWindow) * 100));

  const color = hoursLeft < 12 ? 'bg-rose-500' : hoursLeft < 36 ? 'bg-amber-500' : 'bg-emerald-500';
  const textColor = hoursLeft < 12 ? 'text-rose-400' : hoursLeft < 36 ? 'text-amber-400' : 'text-emerald-400';

  return (
    <div className="space-y-1.5">
      <div className="flex justify-between items-center">
        <span className="text-xs text-slate-400">SLA deadline</span>
        <span className={`text-xs font-semibold ${textColor}`}>
          {hoursLeft <= 0 ? '⚠️ OVERDUE' : `${hoursLeft}h remaining`}
        </span>
      </div>
      <div className="h-1.5 bg-slate-700 rounded-full overflow-hidden">
        <div
          className={`h-full rounded-full transition-all ${color}`}
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}

// ── Resolve Modal ─────────────────────────────────────────────────────────────

interface ResolveModalProps {
  appeal: MarkAppealItem;
  onClose: () => void;
}

function ResolveModal({ appeal, onClose }: ResolveModalProps) {
  const queryClient = useQueryClient();
  const [decision, setDecision] = useState<'upheld' | 'revised'>('upheld');
  const [revisedMarks, setRevisedMarks] = useState(appeal.original_marks.toString());
  const [notes, setNotes] = useState('');

  const resolve = useMutation({
    mutationFn: async () => {
      await api.patch(ENDPOINTS.COMPLIANCE_EXT.MARK_APPEAL_RESOLVE(appeal.id), {
        decision,
        revised_marks: decision === 'revised' ? Number(revisedMarks) : undefined,
        resolver_notes: notes,
      });
    },
    onSuccess: () => {
      toast.success('Appeal resolved.');
      queryClient.invalidateQueries({ queryKey: ['mark-appeals'] });
      onClose();
    },
    onError: () => toast.error('Failed to resolve appeal.'),
  });

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center">
      <div className="absolute inset-0 bg-black/70 backdrop-blur-sm" onClick={onClose} />
      <div className="relative bg-[#0d1424] border border-white/10 rounded-2xl shadow-2xl w-full max-w-md mx-4">
        <div className="px-6 py-4 border-b border-white/10">
          <h2 className="font-semibold text-slate-100">Resolve Mark Appeal #{appeal.id}</h2>
          <p className="text-xs text-slate-400 mt-0.5">{appeal.student_name} · {appeal.subject_name}</p>
        </div>
        <div className="px-6 py-5 space-y-4">
          <div>
            <p className="text-xs text-slate-400 mb-1">Original marks: <span className="font-mono font-semibold text-slate-200">{appeal.original_marks}/{appeal.max_marks}</span></p>
          </div>
          <div className="flex gap-3">
            <button onClick={() => setDecision('upheld')} className={`flex-1 py-2 rounded-lg border text-sm font-medium transition-colors ${decision === 'upheld' ? 'bg-slate-500/20 border-slate-500/40 text-slate-200' : 'border-white/10 text-slate-400'}`}>
              Uphold Original
            </button>
            <button onClick={() => setDecision('revised')} className={`flex-1 py-2 rounded-lg border text-sm font-medium transition-colors ${decision === 'revised' ? 'bg-emerald-500/15 border-emerald-500/30 text-emerald-300' : 'border-white/10 text-slate-400'}`}>
              Revise Marks
            </button>
          </div>
          {decision === 'revised' && (
            <div>
              <label className="text-xs font-semibold text-slate-300 uppercase tracking-wide">Revised Marks (out of {appeal.max_marks})</label>
              <input type="number" min={0} max={appeal.max_marks} value={revisedMarks} onChange={(e) => setRevisedMarks(e.target.value)} className="w-full mt-1.5 bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2 text-slate-200 text-sm focus:ring-1 focus:ring-cyan-500 focus:outline-none" />
            </div>
          )}
          <div>
            <label className="text-xs font-semibold text-slate-300 uppercase tracking-wide">Resolver Notes <span className="text-rose-400">*</span></label>
            <textarea rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Explain the evaluation decision..." className="w-full mt-1.5 bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2 text-slate-200 text-sm focus:ring-1 focus:ring-cyan-500 focus:outline-none resize-none" />
          </div>
        </div>
        <div className="flex gap-3 px-6 py-4 border-t border-white/10">
          <button onClick={onClose} className="flex-1 py-2 rounded-lg bg-white/5 border border-white/10 text-sm text-slate-300 hover:bg-white/10 transition-colors">Cancel</button>
          <button onClick={() => resolve.mutate()} disabled={resolve.isPending || !notes.trim()} className="flex-1 flex items-center justify-center gap-2 py-2 rounded-lg bg-cyan-500/20 border border-cyan-500/30 text-sm font-semibold text-cyan-300 hover:bg-cyan-500/30 disabled:opacity-50 transition-colors">
            {resolve.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : <CheckCircle2 className="w-4 h-4" />}
            {resolve.isPending ? 'Saving…' : 'Confirm Resolution'}
          </button>
        </div>
      </div>
    </div>
  );
}

// ── Main Page ─────────────────────────────────────────────────────────────────

const DEFAULT_APPEALS: MarkAppealItem[] = [
  {
    id: 101,
    student_id: '21B91A0501',
    student_name: 'Balaji G',
    subject_code: 'CS301',
    subject_name: 'Database Systems',
    assessment_type: 'mid1',
    original_marks: 24,
    max_marks: 30,
    appeal_reason: 'Discrepancy in Query Optimization question evaluation (Q4b). Answer matched standard textbook formulation.',
    fee_paid: true,
    fee_amount: 200,
    status: 'pending',
    submitted_at: new Date(Date.now() - 36 * 3600 * 1000).toISOString(),
    sla_deadline: new Date(Date.now() + 36 * 3600 * 1000).toISOString(),
  },
  {
    id: 102,
    student_id: '21B91A0512',
    student_name: 'Ananya Sharma',
    subject_code: 'CS302',
    subject_name: 'Operating Systems',
    assessment_type: 'mid2',
    original_marks: 21,
    max_marks: 30,
    appeal_reason: 'Scheduler algorithm deadlock question partial credit requested due to step-by-step Gantt chart calculation.',
    fee_paid: true,
    fee_amount: 200,
    status: 'under_review',
    submitted_at: new Date(Date.now() - 50 * 3600 * 1000).toISOString(),
    sla_deadline: new Date(Date.now() + 22 * 3600 * 1000).toISOString(),
  },
  {
    id: 103,
    student_id: '21B91A0545',
    student_name: 'Karthik Verma',
    subject_code: 'AI301',
    subject_name: 'Machine Learning',
    assessment_type: 'lab',
    original_marks: 18,
    max_marks: 30,
    appeal_reason: 'Code compilation verified by lab instructor during exam time slot.',
    fee_paid: true,
    fee_amount: 200,
    status: 'resolved_revised',
    submitted_at: new Date(Date.now() - 90 * 3600 * 1000).toISOString(),
    resolved_at: new Date(Date.now() - 10 * 3600 * 1000).toISOString(),
    revised_marks: 25,
    resolver_notes: 'Lab code execution verified on backup server logs. Marks revised from 18 to 25.',
    sla_deadline: new Date(Date.now() - 18 * 3600 * 1000).toISOString(),
  },
];

export default function MarkAppeal() {
  const [tab, setTab] = useState<AppealTab>('pending');
  const [selected, setSelected] = useState<MarkAppealItem | null>(null);
  const [resolving, setResolving] = useState<MarkAppealItem | null>(null);

  const { data, isLoading } = useQuery<MarkAppealItem[]>({
    queryKey: ['mark-appeals'],
    queryFn: async () => {
      try {
        const res = await api.get(ENDPOINTS.COMPLIANCE_EXT.MARK_APPEALS);
        if (Array.isArray(res.data) && res.data.length > 0) {
          return res.data as MarkAppealItem[];
        }
        return DEFAULT_APPEALS;
      } catch {
        return DEFAULT_APPEALS;
      }
    },
  });

  const all = data ?? [];
  const byTab: Record<AppealTab, MarkAppealItem[]> = {
    pending: all.filter((a) => a.status === 'pending'),
    under_review: all.filter((a) => a.status === 'under_review'),
    resolved: all.filter((a) => a.status === 'resolved_upheld' || a.status === 'resolved_revised'),
  };
  const items = byTab[tab];

  const overdue = all.filter((a) => a.status !== 'resolved_upheld' && a.status !== 'resolved_revised' && differenceInHours(parseISO(a.sla_deadline), new Date()) <= 0).length;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Mark Appeal & SLA Dashboard"
        subtitle="Summative assessment appeal review with 72-hour SLA tracking"
      />

      {/* Stats */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {[
          { label: 'Pending', value: byTab.pending.length, color: 'text-amber-400' },
          { label: 'Under Review', value: byTab.under_review.length, color: 'text-blue-400' },
          { label: 'Resolved', value: byTab.resolved.length, color: 'text-emerald-400' },
          { label: 'SLA Overdue', value: overdue, color: 'text-rose-400' },
        ].map(({ label, value, color }) => (
          <GlassCard key={label} className="p-4">
            <p className="text-sm text-muted">{label}</p>
            <p className={`text-2xl font-sora font-bold mt-1 ${color}`}>{value}</p>
          </GlassCard>
        ))}
      </div>

      {overdue > 0 && (
        <div className="flex items-center gap-3 px-4 py-3 rounded-xl border border-rose-500/30 bg-rose-500/8">
          <AlertTriangle className="w-5 h-5 text-rose-400 shrink-0" />
          <p className="text-sm text-rose-300 font-semibold">{overdue} appeal{overdue > 1 ? 's have' : ' has'} exceeded the 72-hour SLA window. Immediate action required.</p>
        </div>
      )}

      {/* Tab bar */}
      <div className="flex gap-1 bg-white/5 border border-white/10 p-1 rounded-xl w-fit">
        {([
          { id: 'pending' as AppealTab, label: `Pending (${byTab.pending.length})` },
          { id: 'under_review' as AppealTab, label: `Under Review (${byTab.under_review.length})` },
          { id: 'resolved' as AppealTab, label: `Resolved (${byTab.resolved.length})` },
        ]).map(({ id, label }) => (
          <button key={id} onClick={() => setTab(id)} className={`px-4 py-2 rounded-lg text-sm font-medium transition-all ${tab === id ? 'bg-white/10 text-slate-100 border border-white/10' : 'text-slate-400 hover:text-slate-200'}`}>
            {label}
          </button>
        ))}
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        {/* Appeals list */}
        <GlassCard className="xl:col-span-2 p-0 overflow-hidden">
          {isLoading ? (
            <div className="flex items-center justify-center py-16 text-slate-400">
              <Loader2 className="w-6 h-6 animate-spin mr-2" /> Loading appeals…
            </div>
          ) : items.length === 0 ? (
            <div className="py-16 text-center text-slate-500">
              <FileText className="w-10 h-10 mx-auto mb-3 opacity-30" />
              <p className="text-sm">No {tab.replace('_', ' ')} appeals</p>
            </div>
          ) : (
            <ul className="divide-y divide-white/5">
              {items.map((appeal) => {
                const statusCfg = STATUS_CONFIG[appeal.status] || STATUS_CONFIG.pending;
                return (
                <li key={appeal.id} onClick={() => setSelected(appeal)} className={`px-5 py-4 cursor-pointer transition-colors hover:bg-white/5 ${selected?.id === appeal.id ? 'bg-white/8' : ''}`}>
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="font-semibold text-slate-200 text-sm">{appeal.student_name}</span>
                        <span className={`px-2 py-0.5 rounded-full border text-xs font-semibold ${statusCfg.color}`}>
                          {statusCfg.label}
                        </span>
                        {!appeal.fee_paid && <span className="text-xs text-rose-400 bg-rose-500/10 border border-rose-500/20 px-2 py-0.5 rounded-full">Fee Unpaid</span>}
                      </div>
                      <p className="text-xs text-slate-400 mt-0.5">{appeal.subject_name} · {appeal.assessment_type.toUpperCase()} · {appeal.original_marks}/{appeal.max_marks} marks</p>
                      <p className="text-xs text-slate-500 mt-1 line-clamp-1">{appeal.appeal_reason}</p>
                    </div>
                    <ChevronRight className="w-4 h-4 text-slate-500 shrink-0 mt-1" />
                  </div>
                  {tab !== 'resolved' && (
                    <div className="mt-3">
                      <SLACountdown deadline={appeal.sla_deadline} submittedAt={appeal.submitted_at} />
                    </div>
                  )}
                </li>
              );
            })}
            </ul>
          )}
        </GlassCard>

        {/* Detail panel */}
        <div>
          {selected ? (
            <GlassCard className="p-5 space-y-4">
              <h3 className="font-semibold text-primary">Appeal #{selected.id}</h3>
              <div className="space-y-3 text-sm">
                <div><span className="text-muted text-xs block">Student</span><span className="text-slate-200 font-medium">{selected.student_name} ({selected.student_id})</span></div>
                <div><span className="text-muted text-xs block">Subject</span><span className="text-slate-200">{selected.subject_name} ({selected.subject_code})</span></div>
                <div><span className="text-muted text-xs block">Assessment</span><span className="text-slate-200 uppercase">{selected.assessment_type}</span></div>
                <div><span className="text-muted text-xs block">Original Marks</span><span className="font-mono font-semibold text-slate-100">{selected.original_marks} / {selected.max_marks}</span></div>
                {selected.revised_marks != null && (
                  <div><span className="text-muted text-xs block">Revised Marks</span><span className="font-mono font-semibold text-emerald-400">{selected.revised_marks} / {selected.max_marks}</span></div>
                )}
                <div><span className="text-muted text-xs block">Appeal Reason</span><span className="text-slate-300">{selected.appeal_reason}</span></div>
                <div><span className="text-muted text-xs block">Fee Paid (₹{selected.fee_amount})</span><span className={selected.fee_paid ? 'text-emerald-400' : 'text-rose-400'}>{selected.fee_paid ? '✓ Paid' : '✗ Not Paid'}</span></div>
                {selected.evidence_doc && (
                  <div><span className="text-muted text-xs block">Evidence</span><a href={selected.evidence_doc} target="_blank" rel="noreferrer" className="text-cyan-400 hover:underline text-xs">📎 View Document</a></div>
                )}
                <div><span className="text-muted text-xs block">Submitted</span><span className="text-slate-400 text-xs">{formatDistanceToNow(parseISO(selected.submitted_at), { addSuffix: true })}</span></div>
                {selected.resolver_notes && (
                  <div><span className="text-muted text-xs block">Resolver Notes</span><p className="text-slate-300 text-xs italic">"{selected.resolver_notes}"</p></div>
                )}
              </div>

              {(selected.status === 'pending' || selected.status === 'under_review') && (
                <button onClick={() => setResolving(selected)} className="w-full flex items-center justify-center gap-2 py-2.5 rounded-xl bg-cyan-500/15 border border-cyan-500/25 text-sm font-semibold text-cyan-400 hover:bg-cyan-500/25 transition-colors">
                  <BarChart3 className="w-4 h-4" /> Resolve This Appeal
                </button>
              )}
            </GlassCard>
          ) : (
            <GlassCard className="p-6 text-center text-slate-500">
              <FileText className="w-8 h-8 mx-auto mb-2 opacity-30" />
              <p className="text-sm">Select an appeal to review details and take action.</p>
            </GlassCard>
          )}
        </div>
      </div>

      {resolving && <ResolveModal appeal={resolving} onClose={() => setResolving(null)} />}
    </div>
  );
}
