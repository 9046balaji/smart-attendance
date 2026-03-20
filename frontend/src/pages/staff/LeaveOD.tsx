import { useState } from 'react';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';
import DataTable from '@/components/ui/DataTable';
import Badge from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import {
  useODRequests,
  useReviewODRequest,
  useCondonationRequests,
  useReviewCondonation,
  useHolidays,
} from '@/hooks/useLeaveOD';

export default function LeaveOD() {
  const [page, setPage] = useState(1);
  const params = { page, page_size: 20 };

  const odQuery = useODRequests(params);
  const condonationQuery = useCondonationRequests(params);
  const holidaysQuery = useHolidays();

  const reviewOD = useReviewODRequest();
  const reviewCondonation = useReviewCondonation();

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

      <GlassCard className="p-0 overflow-hidden">
        <div className="p-4 border-b border-white/10">
          <h3 className="font-sora font-semibold text-primary">OD Requests</h3>
        </div>
        <DataTable
          loading={odQuery.isLoading}
          data={odQuery.data?.items ?? []}
          columns={[
            { key: 'student_name', header: 'Student' },
            { key: 'event_name', header: 'Event' },
            {
              key: 'status',
              header: 'Status',
              render: (row: { status: 'pending' | 'approved' | 'rejected' }) => <Badge variant={row.status} />,
            },
            {
              key: 'actions',
              header: 'Actions',
              render: (row: { id: string; status: 'pending' | 'approved' | 'rejected' }) => (
                <div className="flex gap-2">
                  <Button
                    size="sm"
                    variant="secondary"
                    isLoading={reviewOD.isPending}
                    disabled={row.status !== 'pending'}
                    onClick={() => reviewOD.mutate({ id: Number(row.id), status: 'approved' })}
                  >
                    Approve
                  </Button>
                  <Button
                    size="sm"
                    variant="danger"
                    isLoading={reviewOD.isPending}
                    disabled={row.status !== 'pending'}
                    onClick={() => reviewOD.mutate({ id: Number(row.id), status: 'rejected' })}
                  >
                    Reject
                  </Button>
                </div>
              ),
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

      <GlassCard className="p-0 overflow-hidden">
        <div className="p-4 border-b border-white/10">
          <h3 className="font-sora font-semibold text-primary">Condonation Requests</h3>
        </div>
        <DataTable
          loading={condonationQuery.isLoading}
          data={condonationQuery.data?.items ?? []}
          columns={[
            { key: 'student_name', header: 'Student' },
            { key: 'subject_name', header: 'Subject' },
            {
              key: 'status',
              header: 'Status',
              render: (row: { status: 'pending' | 'approved' | 'rejected' }) => <Badge variant={row.status} />,
            },
            {
              key: 'actions',
              header: 'Actions',
              render: (row: { id: string; status: 'pending' | 'approved' | 'rejected' }) => (
                <div className="flex gap-2">
                  <Button
                    size="sm"
                    variant="secondary"
                    isLoading={reviewCondonation.isPending}
                    disabled={row.status !== 'pending'}
                    onClick={() => reviewCondonation.mutate({ id: Number(row.id), status: 'approved' })}
                  >
                    Approve
                  </Button>
                  <Button
                    size="sm"
                    variant="danger"
                    isLoading={reviewCondonation.isPending}
                    disabled={row.status !== 'pending'}
                    onClick={() => reviewCondonation.mutate({ id: Number(row.id), status: 'rejected' })}
                  >
                    Reject
                  </Button>
                </div>
              ),
            },
          ]}
        />
      </GlassCard>
    </div>
  );
}
