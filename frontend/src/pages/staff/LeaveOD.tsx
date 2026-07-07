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

type LeaveSelection =
  | { kind: 'od'; request: ODRequest }
  | { kind: 'condonation'; request: CondonationRequest }
  | null;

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
      // TODO(api): Return faculty-stage timestamp and review note for complete audit trail.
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
  const finalState: ApprovalTimelineStep['state'] =
    request.hod_decision === 'rejected' || request.status === 'rejected'
      ? 'rejected'
      : request.hod_decision === 'approved' || request.status === 'approved'
        ? 'complete'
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
      id: `cond-${request.id}-review`,
      title: 'Under Review',
      roleLabel: 'Faculty/HOD Review',
      state: finalState === 'pending' ? 'pending' : 'complete',
      actor: request.hod_id ?? request.reviewed_by ?? undefined,
      timestamp: finalState === 'pending' ? null : request.reviewed_at ?? request.resolved_at ?? null,
      // TODO(api): expose per-transition review comments and timestamps as approval history.
      comment: request.review_note ?? null,
    },
    {
      id: `cond-${request.id}-final`,
      title: finalState === 'rejected' ? 'Rejected' : 'Approved',
      roleLabel: 'Final Decision',
      state: finalState,
      actor: request.hod_id ?? request.reviewed_by ?? undefined,
      timestamp: finalState === 'pending' ? null : request.reviewed_at ?? request.resolved_at ?? null,
      comment: request.hod_remarks ?? null,
    },
  ]
}

export default function LeaveOD() {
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

  return (
    <div className="space-y-6">
      <PageHeader title="Leave & OD Requests" subtitle="Review OD, condonation, and holiday-aware scheduling" />

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <GlassCard className="p-4">
          <p className="text-sm text-muted">OD Requests</p>
          <p className="text-2xl font-sora font-semibold text-primary">{odQuery.data?.total ?? 0}</p>
        </GlassCard>
        <GlassCard className="p-4">
          <p className="text-sm text-muted">Condonation Requests</p>
          <p className="text-2xl font-sora font-semibold text-primary">{condonationQuery.data?.total ?? 0}</p>
        </GlassCard>
        <GlassCard className="p-4">
          <p className="text-sm text-muted">Holidays</p>
          <p className="text-2xl font-sora font-semibold text-primary">{holidaysQuery.data?.length ?? 0}</p>
        </GlassCard>
      </div>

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

        <ApprovalTimeline
          title="OD Decision Timeline"
          subtitle={selection?.kind === 'od' ? timelineSubtitle : 'Pick an OD request row to inspect transitions.'}
          steps={selection?.kind === 'od' ? timelineSteps : []}
          emptyMessage="No OD request selected. Click an OD row to view submitted/review/final transitions."
        />
      </div>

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
                key: 'status',
                header: 'Status',
                render: (row) => {
                  const condRow = row as unknown as CondonationRequest;
                  const statusLabel = condRow.hod_decision ?? condRow.status ?? 'pending';
                  return <Badge variant={statusLabel} label={statusLabel} />;
                },
              },
              {
                key: 'actions',
                header: 'Actions',
                render: (row) => {
                  const condRow = row as unknown as CondonationRequest;
                  return (
                    <div className="flex gap-2">
                      <Button
                        size="sm"
                        variant="secondary"
                        isLoading={reviewCondonation.isPending}
                        disabled={(condRow.hod_decision ?? condRow.status) !== 'pending'}
                        onClick={() => reviewCondonation.mutate({ id: Number(condRow.id), hod_decision: 'approved' })}
                      >
                        Approve
                      </Button>
                      <Button
                        size="sm"
                        variant="danger"
                        isLoading={reviewCondonation.isPending}
                        disabled={(condRow.hod_decision ?? condRow.status) !== 'pending'}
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

        <ApprovalTimeline
          title="Condonation Decision Timeline"
          subtitle={selection?.kind === 'condonation' ? timelineSubtitle : 'Pick a condonation request row to inspect transitions.'}
          steps={selection?.kind === 'condonation' ? timelineSteps : []}
          emptyMessage="No condonation request selected. Click a row to inspect submitted/review/final decisions."
        />
      </div>
    </div>
  );
}
