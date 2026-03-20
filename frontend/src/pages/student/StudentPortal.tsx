import { useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ENDPOINTS } from '@/api/endpoints';
import { api } from '@/api/client';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';
import DataTable from '@/components/ui/DataTable';
import Badge from '@/components/ui/Badge';

interface StudentProfile {
  id: string;
  name: string;
  department?: string;
  section?: string;
  year?: number;
  roll_number?: string;
}

interface StudentAttendanceRow {
  subject_name: string;
  attended: number;
  total: number;
  percentage: number;
  eligibility?: 'eligible' | 'conditional' | 'barred';
}

interface StudentODRequest {
  id: string;
  event_name: string;
  status: 'pending' | 'approved' | 'rejected';
  requested_at: string;
}

export default function StudentPortal() {
  const meQuery = useQuery<StudentProfile>({
    queryKey: ['student', 'me'],
    queryFn: async () => (await api.get<StudentProfile>(ENDPOINTS.STUDENT_PORTAL.ME)).data,
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });

  const attendanceQuery = useQuery<StudentAttendanceRow[]>({
    queryKey: ['student', 'attendance'],
    queryFn: async () => (await api.get<StudentAttendanceRow[]>(ENDPOINTS.STUDENT_PORTAL.ATTENDANCE)).data,
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });

  const odQuery = useQuery<StudentODRequest[]>({
    queryKey: ['student', 'od-requests'],
    queryFn: async () => (await api.get<StudentODRequest[]>(ENDPOINTS.STUDENT_PORTAL.OD_REQUESTS)).data,
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });

  const overall = useMemo(() => {
    const rows = attendanceQuery.data ?? [];
    if (!rows.length) return 0;
    return Math.round(rows.reduce((sum, row) => sum + row.percentage, 0) / rows.length);
  }, [attendanceQuery.data]);

  return (
    <div className="space-y-6">
      <PageHeader title="Student Portal" subtitle="Attendance, eligibility, and OD request tracking" />

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <GlassCard className="p-4">
          <p className="text-sm text-muted">Student</p>
          <p className="text-lg font-sora font-semibold text-primary">{meQuery.data?.name ?? '-'}</p>
          <p className="text-xs text-muted mt-1">{meQuery.data?.roll_number ?? ''}</p>
        </GlassCard>
        <GlassCard className="p-4">
          <p className="text-sm text-muted">Program</p>
          <p className="text-lg font-sora font-semibold text-primary">
            {meQuery.data?.department ?? '-'} {meQuery.data?.year ? `• Y${meQuery.data.year}` : ''}
          </p>
          <p className="text-xs text-muted mt-1">Section {meQuery.data?.section ?? '-'}</p>
        </GlassCard>
        <GlassCard className="p-4">
          <p className="text-sm text-muted">Overall Attendance</p>
          <p className="text-lg font-sora font-semibold text-primary">{overall}%</p>
          <p className="text-xs text-muted mt-1">Across all subjects</p>
        </GlassCard>
      </div>

      <GlassCard className="p-0 overflow-hidden">
        <div className="p-4 border-b border-white/10">
          <h3 className="font-sora font-semibold text-primary">Subject-wise Attendance</h3>
        </div>
        <DataTable
          loading={attendanceQuery.isLoading}
          data={attendanceQuery.data ?? []}
          columns={[
            { key: 'subject_name', header: 'Subject' },
            {
              key: 'attended',
              header: 'Sessions',
              render: (row: StudentAttendanceRow) => `${row.attended}/${row.total}`,
            },
            {
              key: 'percentage',
              header: 'Attendance %',
              render: (row: StudentAttendanceRow) => `${row.percentage}%`,
            },
            {
              key: 'eligibility',
              header: 'Status',
              render: (row: StudentAttendanceRow) => <Badge variant={row.eligibility ?? 'pending'} />,
            },
          ]}
          emptyMessage="No attendance data available"
        />
      </GlassCard>

      <GlassCard className="p-0 overflow-hidden">
        <div className="p-4 border-b border-white/10">
          <h3 className="font-sora font-semibold text-primary">OD Requests</h3>
        </div>
        <DataTable
          loading={odQuery.isLoading}
          data={odQuery.data ?? []}
          columns={[
            { key: 'event_name', header: 'Event' },
            {
              key: 'status',
              header: 'Status',
              render: (row: StudentODRequest) => <Badge variant={row.status === 'approved' ? 'eligible' : row.status === 'rejected' ? 'barred' : 'pending'} label={row.status} />,
            },
            { key: 'requested_at', header: 'Requested At' },
          ]}
          emptyMessage="No OD requests yet"
        />
      </GlassCard>
    </div>
  );
}
