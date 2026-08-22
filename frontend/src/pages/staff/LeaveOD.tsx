import { useMemo, useState } from 'react';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';
import DataTable from '@/components/ui/DataTable';
import Badge from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import ApprovalTimeline, { type ApprovalTimelineStep } from '@/components/common/ApprovalTimeline';
import {
  useODRequests,
  useReviewODRequest,
  useCondonationRequests,
  useReviewCondonation,
  useHolidays,
} from '@/hooks/useLeaveOD';
import type { ApprovalHistoryItem, CondonationRequest, ODRequest } from '@/types/api';
import {
  CONDONATION_GROUND_LABELS,
  CONDONATION_GROUND_ICONS,
  CONDONATION_GROUND_DOC_LABELS,
  type CondonationGround,
} from '@/types/api';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import { ShieldCheck, ShieldX, GraduationCap, AlertTriangle, Loader2, CheckCircle2, XCircle, Clock } from 'lucide-react';
import toast from 'react-hot-toast';

// ── Types ──────────────────────────────────────────────────────────────────────

type LeaveTab = 'od' | 'condonation' | 'vc_queue';

type LeaveSelection =
  | { kind: 'od'; request: ODRequest }
  | { kind: 'condonation'; request: CondonationRequest }
  | null;

// ── Condonation Ground Badge ───────────────────────────────────────────────────

const VALID_GROUNDS: CondonationGround[] = ['ill-health', 'social-obligation', 'sports-cultural', 'placement'];

const GROUND_COLORS: Record<CondonationGround, string> = {
  'ill-health': 'bg-rose-500/15 border-rose-500/30 text-rose-300',
  'social-obligation': 'bg-blue-500/15 border-blue-500/30 text-blue-300',
  'sports-cultural': 'bg-amber-500/15 border-amber-500/30 text-amber-300',
  'placement': 'bg-emerald-500/15 border-emerald-500/30 text-emerald-300',
};

function isValidGround(ground?: string | null): ground is CondonationGround {
  return !!ground && VALID_GROUNDS.includes(ground as CondonationGround);
}

interface CondonationGroundBadgeProps {
  ground?: string | null;
  size?: 'sm' | 'md';
}

function CondonationGroundBadge({ ground, size = 'sm' }: CondonationGroundBadgeProps) {
  const valid = isValidGround(ground);
  const label = valid
    ? `${CONDONATION_GROUND_ICONS[ground]} ${CONDONATION_GROUND_LABELS[ground]}`
    : ground
      ? `⚠️ ${ground} (non-standard)`
      : '⚠️ No ground specified';

  const colorClass = valid
    ? GROUND_COLORS[ground]
    : 'bg-rose-500/10 border-rose-500/30 text-rose-400';

  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2.5 font-semibold ${
        size === 'md' ? 'py-1 text-sm' : 'py-0.5 text-xs'
      } ${colorClass}`}
    >
      {label}
    </span>
  );
}

// ── VC Committee Queue hooks ───────────────────────────────────────────────────

function useVCCondonationQueue(params: { page: number; page_size: number }) {
  return useQuery({
    queryKey: ['vc-condonation-queue', params],
    queryFn: async () => {
      const res = await api.get(ENDPOINTS.LEAVE_OD.CONDONATION_VC_QUEUE, { params });
      return res.data as { items: CondonationRequest[]; total: number; page: number; page_size: number };
    },
  });
}

function useVCDecideCondonation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, decision, remarks }: { id: number; decision: 'approved' | 'rejected'; remarks: string }) => {
      const res = await api.patch(ENDPOINTS.LEAVE_OD.CONDONATION_VC_DECIDE(id), { decision, remarks });
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['vc-condonation-queue'] });
      queryClient.invalidateQueries({ queryKey: ['condonation-requests'] });
      toast.success('VC Committee decision recorded.');
    },
    onError: () => {
      toast.error('Failed to record VC decision. Please try again.');
    },
  });
}

// ── VC Decision Modal ──────────────────────────────────────────────────────────

interface VCDecisionModalProps {
  request: CondonationRequest;
  decision: 'approved' | 'rejected';
  onClose: () => void;
}

function VCDecisionModal({ request, decision, onClose }: VCDecisionModalProps) {
  const [remarks, setRemarks] = useState('');
  const vcDecide = useVCDecideCondonation();

  const handleSubmit = async () => {
    if (!remarks.trim()) {
      toast.error('VC committee remarks are required for audit trail.');
      return;
    }
    await vcDecide.mutateAsync({ id: Number(request.id), decision, remarks });
    onClose();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center" aria-modal="true" role="dialog">
      <div className="absolute inset-0 bg-black/70 backdrop-blur-sm cursor-pointer" onClick={onClose} />
      <div className="relative bg-[#0d1424] border border-white/10 rounded-2xl shadow-2xl w-full max-w-md mx-4 overflow-hidden">
        <div className={`px-6 py-4 border-b border-white/10 flex items-center gap-3 ${
          decision === 'approved' ? 'bg-emerald-500/8' : 'bg-rose-500/8'
        }`}>
          {decision === 'approved' ? (
            <ShieldCheck className="w-5 h-5 text-emerald-400" />
          ) : (
            <ShieldX className="w-5 h-5 text-rose-400" />
          )}
          <div>
            <h2 className="font-semibold text-slate-100">
              VC Committee — {decision === 'approved' ? 'Final Approval' : 'Final Rejection'}
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              {request.student_name ?? request.student_id} · {request.subject_name ?? request.subject_code}
            </p>
          </div>
        </div>

        <div className="px-6 py-5 space-y-4">
          {/* Ground & doc requirement reminder */}
          <div className="rounded-lg bg-white/5 border border-white/10 px-4 py-3 space-y-2">
            <p className="text-xs font-semibold text-slate-400 uppercase tracking-wide">Condonation Ground</p>
            <CondonationGroundBadge ground={request.condonation_ground} size="md" />
            {isValidGround(request.condonation_ground) && (
              <p className="text-xs text-slate-500 mt-1">
                📎 {CONDONATION_GROUND_DOC_LABELS[request.condonation_ground]}
              </p>
            )}
            {!isValidGround(request.condonation_ground) && (
              <div className="flex items-center gap-2 mt-1 text-xs text-rose-400">
                <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                Non-standard ground. Verify documentary evidence before approving.
              </div>
            )}
          </div>

          <div className="space-y-1.5">
            <label className="text-xs font-semibold text-slate-300 uppercase tracking-wide">
              VC Committee Remarks <span className="text-rose-400">*</span>
            </label>
            <textarea
              rows={3}
              value={remarks}
              onChange={(e) => setRemarks(e.target.value)}
              placeholder={
                decision === 'approved'
                  ? 'Grounds verified. Documentary evidence accepted. Approving condonation…'
                  : 'State the reason for rejection (e.g., insufficient evidence, ineligible ground)…'
              }
              className="w-full bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2.5 text-sm text-slate-200 focus:ring-1 focus:ring-cyan-500 focus:outline-none resize-none"
            />
            <p className="text-xs text-slate-500">These remarks will be visible in the student's audit trail.</p>
          </div>
        </div>

        <div className="flex items-center justify-end gap-3 px-6 py-4 border-t border-white/10">
          <button
            onClick={onClose}
            className="px-4 py-2 rounded-lg bg-white/5 border border-white/10 text-sm text-slate-300 hover:bg-white/10 transition-colors"
          >
            Cancel
          </button>
          <button
            onClick={handleSubmit}
            disabled={vcDecide.isPending}
            className={`flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-semibold transition-colors disabled:opacity-50 ${
              decision === 'approved'
                ? 'bg-emerald-500/20 border border-emerald-500/30 text-emerald-300 hover:bg-emerald-500/30'
                : 'bg-rose-500/20 border border-rose-500/30 text-rose-300 hover:bg-rose-500/30'
            }`}
          >
            {vcDecide.isPending && <Loader2 className="w-4 h-4 animate-spin" />}
            {decision === 'approved' ? 'Confirm Final Approval' : 'Confirm Rejection'}
          </button>
        </div>
      </div>
    </div>
  );
}

// ── VC Committee Queue Tab ─────────────────────────────────────────────────────

interface VCQueueTabProps {
  page: number;
  onPageChange: (p: number) => void;
}

function VCQueueTab({ page, onPageChange }: VCQueueTabProps) {
  const [selected, setSelected] = useState<CondonationRequest | null>(null);
  const [pendingDecision, setPendingDecision] = useState<{ request: CondonationRequest; decision: 'approved' | 'rejected' } | null>(null);

  const { data, isLoading } = useVCCondonationQueue({ page, page_size: 20 });
  const items = data?.items ?? [];

  return (
    <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
      <GlassCard className="p-0 overflow-hidden xl:col-span-2">
        <div className="p-4 border-b border-white/10 flex items-center gap-3">
          <div className="p-1.5 bg-indigo-500/15 rounded-lg border border-indigo-500/20">
            <GraduationCap className="w-4 h-4 text-indigo-400" />
          </div>
          <div>
            <h3 className="font-sora font-semibold text-primary">VC Committee Queue</h3>
            <p className="text-xs text-muted mt-0.5">Condonations awaiting Vice-Chancellor committee final decision (after HOD approval)</p>
          </div>
        </div>
        <DataTable
          loading={isLoading}
          data={items as unknown as Array<Record<string, unknown>>}
          onRowClick={(row) => setSelected(row as unknown as CondonationRequest)}
          columns={[
            {
              key: 'student_name',
              header: 'Student',
              render: (row) => {
                const r = row as unknown as CondonationRequest;
                return r.student_name ?? r.student_id;
              },
            },
            { key: 'subject_name', header: 'Subject' },
            {
              key: 'condonation_ground',
              header: 'R22 Ground',
              render: (row) => {
                const r = row as unknown as CondonationRequest;
                return <CondonationGroundBadge ground={r.condonation_ground} />;
              },
            },
            {
              key: 'attendance_rate',
              header: 'Attendance',
              render: (row) => {
                const r = row as unknown as CondonationRequest;
                const pct = r.attendance_rate;
                if (pct == null) return <span className="text-slate-500 text-xs">—</span>;
                return (
                  <span className={`text-xs font-semibold font-mono ${pct >= 65 ? 'text-amber-400' : 'text-rose-400'}`}>
                    {pct.toFixed(1)}%
                  </span>
                );
              },
            },
            {
              key: 'actions',
              header: 'VC Decision',
              render: (row) => {
                const r = row as unknown as CondonationRequest;
                return (
                  <div className="flex gap-2" onClick={(e) => e.stopPropagation()}>
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => setPendingDecision({ request: r, decision: 'approved' })}
                    >
                      <CheckCircle2 className="w-3.5 h-3.5 mr-1" />
                      Approve
                    </Button>
                    <Button
                      size="sm"
                      variant="danger"
                      onClick={() => setPendingDecision({ request: r, decision: 'rejected' })}
                    >
                      <XCircle className="w-3.5 h-3.5 mr-1" />
                      Reject
                    </Button>
                  </div>
                );
              },
            },
          ]}
          pagination={{
            page: data?.page ?? 1,
            total: data?.total ?? 0,
            perPage: data?.page_size ?? 20,
            onPageChange,
          }}
        />
        {!isLoading && items.length === 0 && (
          <div className="py-12 text-center text-slate-500">
            <GraduationCap className="w-10 h-10 mx-auto mb-3 opacity-30" />
            <p className="text-sm">No condonations awaiting VC committee decision.</p>
          </div>
        )}
      </GlassCard>

      {/* Detail panel */}
      <div className="space-y-4">
        {selected && (
          <GlassCard className="p-4 space-y-4">
            <h4 className="font-semibold text-primary">Condonation Details</h4>

            <div className="space-y-3 text-sm">
              <div>
                <span className="text-muted block text-xs mb-1">R22 Condonation Ground</span>
                <CondonationGroundBadge ground={selected.condonation_ground} size="md" />
                {isValidGround(selected.condonation_ground) && (
                  <p className="text-xs text-slate-500 mt-1.5">
                    📎 {CONDONATION_GROUND_DOC_LABELS[selected.condonation_ground]}
                  </p>
                )}
                {!isValidGround(selected.condonation_ground) && (
                  <div className="flex items-start gap-2 mt-1.5 text-xs text-amber-400 bg-amber-500/10 border border-amber-500/20 rounded-lg px-3 py-2">
                    <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
                    <span>This ground is not one of the 4 VFSTR R22-approved grounds. Additional verification required before approving.</span>
                  </div>
                )}
              </div>

              <div>
                <span className="text-muted block text-xs">Student Reason</span>
                <span className="text-slate-300">{selected.reason}</span>
              </div>

              {selected.attendance_rate != null && (
                <div>
                  <span className="text-muted block text-xs">Attendance Rate</span>
                  <span className={`font-semibold font-mono text-base ${
                    selected.attendance_rate >= 65 ? 'text-amber-400' : 'text-rose-400'
                  }`}>
                    {selected.attendance_rate.toFixed(1)}%
                  </span>
                  {selected.required_rate != null && (
                    <span className="text-slate-500 text-xs ml-2">/ {selected.required_rate}% required</span>
                  )}
                </div>
              )}

              {selected.supporting_doc_path && (
                <div>
                  <span className="text-muted block text-xs">Evidence Document</span>
                  <a
                    href={`${import.meta.env.VITE_API_URL || 'http://localhost:8000'}/${selected.supporting_doc_path}`}
                    target="_blank"
                    rel="noreferrer"
                    className="text-cyan-400 hover:underline font-semibold flex items-center gap-1 mt-0.5 text-sm"
                  >
                    📎 Download / View Attachment
                  </a>
                </div>
              )}

              {selected.hod_remarks && (
                <div>
                  <span className="text-muted block text-xs">HOD Remarks</span>
                  <span className="text-slate-300 text-sm italic">"{selected.hod_remarks}"</span>
                </div>
              )}
            </div>

            <div className="flex gap-2 pt-2 border-t border-white/10">
              <button
                onClick={() => setPendingDecision({ request: selected, decision: 'approved' })}
                className="flex-1 flex items-center justify-center gap-1.5 py-2 rounded-lg bg-emerald-500/15 border border-emerald-500/25 text-xs font-semibold text-emerald-400 hover:bg-emerald-500/25 transition-colors"
              >
                <CheckCircle2 className="w-3.5 h-3.5" />
                VC Approve
              </button>
              <button
                onClick={() => setPendingDecision({ request: selected, decision: 'rejected' })}
                className="flex-1 flex items-center justify-center gap-1.5 py-2 rounded-lg bg-rose-500/15 border border-rose-500/25 text-xs font-semibold text-rose-400 hover:bg-rose-500/25 transition-colors"
              >
                <XCircle className="w-3.5 h-3.5" />
                VC Reject
              </button>
            </div>
          </GlassCard>
        )}

        {!selected && (
          <GlassCard className="p-6 text-center text-slate-500">
            <Clock className="w-8 h-8 mx-auto mb-2 opacity-30" />
            <p className="text-sm">Select a condonation request to review details and make the final VC committee decision.</p>
          </GlassCard>
        )}
      </div>

      {/* VC Decision Modal */}
      {pendingDecision && (
        <VCDecisionModal
          request={pendingDecision.request}
          decision={pendingDecision.decision}
          onClose={() => setPendingDecision(null)}
        />
      )}
    </div>
  );
}

// ── Timeline mappers ───────────────────────────────────────────────────────────

function mapOdSteps(request: ODRequest): ApprovalTimelineStep[] {
  if (request.approval_history?.length) {
    return request.approval_history.map((step: ApprovalHistoryItem, index) => ({
      id: `od-${request.id}-history-${index}`,
      title: step.step,
      roleLabel: step.role_label,
      state: step.status === 'rejected' ? 'rejected' : step.status === 'complete' ? 'complete' : 'pending',
      actor: step.actor_id,
      timestamp: step.timestamp,
      comment: step.comment,
    }))
  }

  const submittedAt = request.applied_on ?? request.created_at ?? request.requested_at ?? null
  const status = request.status

  const underReviewState: ApprovalTimelineStep['state'] = status === 'pending' ? 'pending' : 'complete'
  const finalState: ApprovalTimelineStep['state'] =
    status === 'rejected' ? 'rejected' : status === 'hod_approved' || status === 'approved' ? 'complete' : 'pending'

  return [
    {
      id: `od-${request.id}-submitted`,
      title: 'Submitted',
      roleLabel: 'Student / Faculty Initiator',
      state: 'complete',
      actor: request.requested_by ?? request.student_id,
      timestamp: submittedAt,
    },
    {
      id: `od-${request.id}-review`,
      title: 'Under Review',
      roleLabel: 'Faculty Reviewer',
      state: underReviewState,
      actor: request.faculty_approved_by ?? undefined,
      timestamp: status === 'faculty_approved' ? request.resolved_at : null,
      comment: request.review_note ?? null,
    },
    {
      id: `od-${request.id}-final`,
      title: status === 'rejected' ? 'Rejected' : 'Approved',
      roleLabel: 'HOD/Admin Decision',
      state: finalState,
      actor: request.hod_approved_by ?? request.reviewed_by ?? undefined,
      timestamp: finalState !== 'pending' ? request.resolved_at ?? request.reviewed_at ?? null : null,
      comment: request.rejection_reason ?? null,
    },
  ]
}

function mapCondonationSteps(request: CondonationRequest): ApprovalTimelineStep[] {
  if (request.approval_history?.length) {
    return request.approval_history.map((step: ApprovalHistoryItem, index) => ({
      id: `cond-${request.id}-history-${index}`,
      title: step.step,
      roleLabel: step.role_label,
      state: step.status === 'rejected' ? 'rejected' : step.status === 'complete' ? 'complete' : 'pending',
      actor: step.actor_id,
      timestamp: step.timestamp,
      comment: step.comment,
    }))
  }

  const submittedAt = request.applied_on ?? request.created_at ?? null

  const hodState: ApprovalTimelineStep['state'] =
    request.status === 'hod_approved' || request.status === 'approved' || request.status === 'vc_approved'
      ? 'complete'
      : request.hod_decision === 'rejected' || request.status === 'rejected'
        ? 'rejected'
        : 'pending'

  const vcState: ApprovalTimelineStep['state'] =
    request.status === 'vc_approved' ? 'complete'
      : request.status === 'vc_rejected' ? 'rejected'
        : request.status === 'hod_approved' ? 'pending'
          : 'pending'

  const finalState: ApprovalTimelineStep['state'] =
    request.hod_decision === 'rejected' || request.status === 'rejected' || request.status === 'vc_rejected'
      ? 'rejected'
      : request.status === 'vc_approved' ? 'complete'
        : 'pending'

  return [
    {
      id: `cond-${request.id}-submitted`,
      title: 'Submitted',
      roleLabel: 'Student Initiator',
      state: 'complete',
      actor: request.student_id,
      timestamp: submittedAt,
    },
    {
      id: `cond-${request.id}-hod`,
      title: 'HOD Review',
      roleLabel: 'Faculty / HOD',
      state: hodState,
      actor: request.hod_id ?? request.reviewed_by ?? undefined,
      timestamp: hodState !== 'pending' ? request.reviewed_at ?? request.resolved_at ?? null : null,
      comment: request.review_note ?? null,
    },
    {
      id: `cond-${request.id}-vc`,
      title: 'VC Committee',
      roleLabel: 'Vice-Chancellor Committee',
      state: vcState,
      actor: request.vc_decided_by ?? undefined,
      timestamp: request.vc_decided_at ?? null,
      comment: request.vc_remarks ?? null,
    },
    {
      id: `cond-${request.id}-final`,
      title: finalState === 'rejected' ? 'Rejected' : 'Approved',
      roleLabel: 'Final Decision',
      state: finalState,
      actor: request.vc_decided_by ?? request.hod_id ?? undefined,
      timestamp: finalState !== 'pending' ? request.vc_decided_at ?? request.resolved_at ?? null : null,
      comment: request.hod_remarks ?? request.vc_remarks ?? null,
    },
  ]
}

// ── Main LeaveOD page ──────────────────────────────────────────────────────────

export default function LeaveOD() {
  const [tab, setTab] = useState<LeaveTab>('od');
  const [page, setPage] = useState(1);
  const [selection, setSelection] = useState<LeaveSelection>(null);
  const params = { page, page_size: 20 };

  const odQuery = useODRequests(params);
  const condonationQuery = useCondonationRequests(params);
  const holidaysQuery = useHolidays();

  const reviewOD = useReviewODRequest();
  const reviewCondonation = useReviewCondonation();

  const odItems = odQuery.data?.items ?? [];
  const condonationItems = condonationQuery.data?.items ?? [];

  const timelineSteps = useMemo<ApprovalTimelineStep[]>(() => {
    if (!selection) return [];
    if (selection.kind === 'od') return mapOdSteps(selection.request);
    return mapCondonationSteps(selection.request);
  }, [selection]);

  const timelineSubtitle = useMemo(() => {
    if (!selection) return 'Select a request from either table to inspect full transition flow.';
    if (selection.kind === 'od') return `OD request #${selection.request.id} for ${selection.request.student_id}`;
    return `Condonation request #${selection.request.id} for ${selection.request.student_id}`;
  }, [selection]);

  // Reset selection when switching tabs
  const handleTabChange = (newTab: LeaveTab) => {
    setTab(newTab);
    setSelection(null);
    setPage(1);
  };

  return (
    <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs">
      <PageHeader
        title="Leave & On-Duty (OD) Governance Desk"
        subtitle="Review student On-Duty approvals, official university condonation requests, and VC committee escalations"
      />

      {/* ── 1. Hero Governance Banner ── */}
      <GlassCard className="py-3 px-4 sm:py-3.5 sm:px-5 relative overflow-hidden bg-gradient-to-r from-cyan-500/10 via-indigo-500/5 to-slate-100 dark:from-slate-900/90 dark:via-[#0a0f1e]/95 dark:to-slate-950/90 border border-slate-200 dark:border-white/10 shadow-md dark:shadow-xl">
        <div className="absolute -right-10 -top-10 w-36 h-36 bg-cyan-500/10 rounded-full blur-2xl pointer-events-none" />
        <div className="absolute -left-10 -bottom-10 w-36 h-36 bg-indigo-500/10 rounded-full blur-2xl pointer-events-none" />

        <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-indigo-500 to-cyan-500 p-0.5 shadow-md shadow-indigo-500/20 shrink-0">
              <div className="w-full h-full bg-white dark:bg-[#0a0f1e] rounded-[10px] flex items-center justify-center font-sora font-extrabold text-base text-indigo-600 dark:text-white">
                <GraduationCap className="w-5 h-5 text-indigo-400" />
              </div>
            </div>

            <div>
              <div className="flex flex-wrap items-center gap-1.5 mb-0.5">
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-bold bg-indigo-100 dark:bg-indigo-500/20 text-indigo-700 dark:text-indigo-400 border border-indigo-300 dark:border-indigo-400/30 flex items-center gap-1">
                  <ShieldCheck className="w-3 h-3 text-indigo-400" />
                  R22 Regulation Compliant
                </span>
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-medium bg-slate-200/60 dark:bg-white/5 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-white/10 flex items-center gap-1">
                  <Clock className="w-3 h-3 text-cyan-400" />
                  Live Review Queue Active
                </span>
              </div>

              <h1 className="text-base sm:text-lg font-bold font-sora text-slate-900 dark:text-white tracking-tight leading-tight">
                Attendance Leave & Condonation Workflow
              </h1>
              <p className="text-[11px] sm:text-xs text-slate-600 dark:text-slate-400 mt-0.5 font-mono">
                Authorize verified academic duty exemptions, evaluate medical condonations, and submit high-priority cases to the Vice-Chancellor committee.
              </p>
            </div>
          </div>
        </div>
      </GlassCard>

      {/* ── 2. Top Metric KPI Cards ── */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-6">
        <GlassCard glow="cyan" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">
              Active OD Requests
            </span>
            <div className="p-2 rounded-xl bg-cyan-500/20 text-cyan-400">
              <ShieldCheck className="w-4 h-4" />
            </div>
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-xl sm:text-2xl font-bold font-sora text-slate-900 dark:text-white">
              {odQuery.data?.total ?? 0}
            </span>
            <span className="text-xs font-mono font-bold text-cyan-400">Pending Review</span>
          </div>
        </GlassCard>

        <GlassCard glow="violet" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">
              Condonation Petitions
            </span>
            <div className="p-2 rounded-xl bg-indigo-500/20 text-indigo-400">
              <GraduationCap className="w-4 h-4" />
            </div>
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-xl sm:text-2xl font-bold font-sora text-slate-900 dark:text-white">
              {condonationQuery.data?.total ?? 0}
            </span>
            <span className="text-xs font-mono font-bold text-indigo-400">Under Evaluation</span>
          </div>
        </GlassCard>

        <GlassCard glow="amber" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">
              VC Escalation Queue
            </span>
            <div className="p-2 rounded-xl bg-amber-500/20 text-amber-400">
              <AlertTriangle className="w-4 h-4" />
            </div>
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-xl sm:text-2xl font-bold font-sora text-slate-900 dark:text-white">
              {condonationItems.filter((c) => c.status === 'hod_approved').length}
            </span>
            <span className="text-xs font-mono font-bold text-amber-500">Awaiting Final Order</span>
          </div>
        </GlassCard>

        <GlassCard glow="green" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">
              Academic Holidays
            </span>
            <div className="p-2 rounded-xl bg-emerald-500/20 text-emerald-400">
              <Clock className="w-4 h-4" />
            </div>
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-xl sm:text-2xl font-bold font-sora text-slate-900 dark:text-white">
              {holidaysQuery.data?.length ?? 0}
            </span>
            <span className="text-xs font-mono font-bold text-emerald-400">Approved Dates</span>
          </div>
        </GlassCard>
      </div>

      {/* ── 3. Tab Segmented Bar ── */}
      <div className="flex gap-1 bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 p-1 rounded-xl w-fit">
        {([
          { id: 'od' as LeaveTab, label: 'OD Requests' },
          { id: 'condonation' as LeaveTab, label: 'Condonation Requests' },
          { id: 'vc_queue' as LeaveTab, label: '⚖️ VC Committee Queue' },
        ]).map(({ id, label }) => (
          <button
            key={id}
            onClick={() => handleTabChange(id)}
            className={`px-4 py-2 rounded-lg text-xs font-sora font-semibold transition-all cursor-pointer ${
              tab === id
                ? 'bg-slate-900 dark:bg-white text-white dark:text-slate-900 shadow-xs'
                : 'text-slate-500 hover:text-slate-900 dark:hover:text-white'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {/* OD Requests Tab */}
      {tab === 'od' && (
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
          <GlassCard className="p-0 overflow-hidden xl:col-span-2">
            <div className="p-4 border-b border-white/10">
              <h3 className="font-sora font-semibold text-primary">OD Requests</h3>
            </div>
            <DataTable
              loading={odQuery.isLoading}
              data={odItems as unknown as Array<Record<string, unknown>>}
              onRowClick={(row) => setSelection({ kind: 'od', request: row as unknown as ODRequest })}
              columns={[
                {
                  key: 'student_name',
                  header: 'Student',
                  render: (row) => {
                    const odRow = row as unknown as ODRequest;
                    return odRow.student_name ?? odRow.student_id;
                  },
                },
                { key: 'event_name', header: 'Event' },
                {
                  key: 'status',
                  header: 'Status',
                  render: (row) => {
                    const odRow = row as unknown as ODRequest;
                    return <Badge variant={odRow.status} label={odRow.status.replace('_', ' ')} />;
                  },
                },
                {
                  key: 'actions',
                  header: 'Actions',
                  render: (row) => {
                    const odRow = row as unknown as ODRequest;
                    return (
                      <div className="flex gap-2">
                        <Button
                          size="sm"
                          variant="secondary"
                          isLoading={reviewOD.isPending}
                          disabled={odRow.status !== 'pending'}
                          onClick={() => reviewOD.mutate({ id: Number(odRow.id), status: 'faculty_approved' })}
                        >
                          Approve
                        </Button>
                        <Button
                          size="sm"
                          variant="danger"
                          isLoading={reviewOD.isPending}
                          disabled={odRow.status !== 'pending'}
                          onClick={() => reviewOD.mutate({ id: Number(odRow.id), status: 'rejected' })}
                        >
                          Reject
                        </Button>
                      </div>
                    );
                  },
                },
              ]}
              pagination={{
                page: odQuery.data?.page ?? 1,
                total: odQuery.data?.total ?? 0,
                perPage: odQuery.data?.page_size ?? 20,
                onPageChange: setPage,
              }}
            />
          </GlassCard>

          <div className="space-y-4">
            {selection?.kind === 'od' && (
              <GlassCard className="p-4 space-y-3">
                <h4 className="font-semibold text-primary">OD Request Details</h4>
                <div className="text-sm space-y-2">
                  <div>
                    <span className="text-muted block text-xs">Event Name</span>
                    <span className="font-semibold text-slate-200">{selection.request.event_name}</span>
                  </div>
                  <div>
                    <span className="text-muted block text-xs">Reason</span>
                    <span className="text-slate-300">{selection.request.reason}</span>
                  </div>
                </div>
              </GlassCard>
            )}
            <ApprovalTimeline
              title="OD Decision Timeline"
              subtitle={selection?.kind === 'od' ? timelineSubtitle : 'Pick an OD request row to inspect transitions.'}
              steps={selection?.kind === 'od' ? timelineSteps : []}
              emptyMessage="No OD request selected. Click an OD row to view submitted/review/final transitions."
            />
          </div>
        </div>
      )}

      {/* Condonation Requests Tab */}
      {tab === 'condonation' && (
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
          <GlassCard className="p-0 overflow-hidden xl:col-span-2">
            <div className="p-4 border-b border-white/10">
              <h3 className="font-sora font-semibold text-primary">Condonation Requests</h3>
            </div>
            <DataTable
              loading={condonationQuery.isLoading}
              data={condonationItems as unknown as Array<Record<string, unknown>>}
              onRowClick={(row) => setSelection({ kind: 'condonation', request: row as unknown as CondonationRequest })}
              columns={[
                {
                  key: 'student_name',
                  header: 'Student',
                  render: (row) => {
                    const condRow = row as unknown as CondonationRequest;
                    return condRow.student_name ?? condRow.student_id;
                  },
                },
                { key: 'subject_name', header: 'Subject' },
                {
                  key: 'condonation_ground',
                  header: 'R22 Ground',
                  render: (row) => {
                    const condRow = row as unknown as CondonationRequest;
                    return <CondonationGroundBadge ground={condRow.condonation_ground} />;
                  },
                },
                {
                  key: 'status',
                  header: 'Status',
                  render: (row) => {
                    const condRow = row as unknown as CondonationRequest;
                    const statusLabel = condRow.status ?? condRow.hod_decision ?? 'pending';
                    return <Badge variant={statusLabel} label={statusLabel.replace('_', ' ')} />;
                  },
                },
                {
                  key: 'actions',
                  header: 'HOD Actions',
                  render: (row) => {
                    const condRow = row as unknown as CondonationRequest;
                    const isReviewable = (condRow.hod_decision ?? condRow.status) === 'pending';
                    return (
                      <div className="flex gap-2">
                        <Button
                          size="sm"
                          variant="secondary"
                          isLoading={reviewCondonation.isPending}
                          disabled={!isReviewable}
                          onClick={() => reviewCondonation.mutate({ id: Number(condRow.id), hod_decision: 'approved' })}
                        >
                          HOD Approve
                        </Button>
                        <Button
                          size="sm"
                          variant="danger"
                          isLoading={reviewCondonation.isPending}
                          disabled={!isReviewable}
                          onClick={() => reviewCondonation.mutate({ id: Number(condRow.id), hod_decision: 'rejected' })}
                        >
                          Reject
                        </Button>
                      </div>
                    );
                  },
                },
              ]}
            />
          </GlassCard>

          <div className="space-y-4">
            {selection?.kind === 'condonation' && (
              <GlassCard className="p-4 space-y-4">
                <h4 className="font-semibold text-primary">Condonation Details</h4>
                <div className="text-sm space-y-3">
                  <div>
                    <span className="text-muted block text-xs mb-1">R22 Condonation Ground</span>
                    <CondonationGroundBadge ground={selection.request.condonation_ground} size="md" />
                    {isValidGround(selection.request.condonation_ground) && (
                      <p className="text-xs text-slate-500 mt-1.5">
                        📎 {CONDONATION_GROUND_DOC_LABELS[selection.request.condonation_ground]}
                      </p>
                    )}
                    {!isValidGround(selection.request.condonation_ground) && (
                      <div className="flex items-start gap-2 mt-1.5 text-xs text-amber-400 bg-amber-500/10 border border-amber-500/20 rounded-lg px-3 py-2">
                        <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
                        <span>Ground is not one of the 4 R22-approved grounds. Extra scrutiny required.</span>
                      </div>
                    )}
                  </div>
                  <div>
                    <span className="text-muted block text-xs">Reason</span>
                    <span className="text-slate-300">{selection.request.reason}</span>
                  </div>
                  {selection.request.supporting_doc_path && (
                    <div>
                      <span className="text-muted block text-xs">Evidence Document</span>
                      <a
                        href={`${import.meta.env.VITE_API_URL || 'http://localhost:8000'}/${selection.request.supporting_doc_path}`}
                        target="_blank"
                        rel="noreferrer"
                        className="text-cyan-400 hover:underline font-semibold flex items-center gap-1 mt-0.5"
                      >
                        📎 Download / View Attachment
                      </a>
                    </div>
                  )}
                  {/* VC status indicator */}
                  {selection.request.status === 'hod_approved' && (
                    <div className="rounded-lg bg-indigo-500/10 border border-indigo-500/20 px-3 py-2.5">
                      <p className="text-xs font-semibold text-indigo-300">⏳ Pending VC Committee Review</p>
                      <p className="text-xs text-slate-400 mt-0.5">This condonation has been HOD-approved and is now in the VC Committee Queue for final decision.</p>
                    </div>
                  )}
                </div>
              </GlassCard>
            )}
            <ApprovalTimeline
              title="Condonation Decision Timeline"
              subtitle={selection?.kind === 'condonation' ? timelineSubtitle : 'Pick a condonation request row to inspect transitions.'}
              steps={selection?.kind === 'condonation' ? timelineSteps : []}
              emptyMessage="No condonation request selected. Click a row to inspect submitted/review/final decisions."
            />
          </div>
        </div>
      )}

      {/* VC Committee Queue Tab */}
      {tab === 'vc_queue' && (
        <VCQueueTab page={page} onPageChange={setPage} />
      )}
    </div>
  );
}
