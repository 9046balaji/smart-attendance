import { useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ENDPOINTS } from '@/api/endpoints';
import { api } from '@/api/client';
import {
  adaptStudentODRequests,
  adaptStudentPortalAttendanceRows,
  adaptStudentProfile,
  type StudentODRequest,
  type StudentProfile,
} from '@/api/adapters';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';
import DataTable from '@/components/ui/DataTable';
import Badge from '@/components/ui/Badge';
import { LTPBreakdown, type LTPSubjectBreakdown } from '@/components/charts/LTPBreakdown';
import type { StudentPortalAttendanceRow } from '@/types/api';

type AttendanceTableRow = StudentPortalAttendanceRow & Record<string, unknown>;
type OdTableRow = StudentODRequest & Record<string, unknown>;

export default function StudentPortal() {
  const meQuery = useQuery<StudentProfile>({
    queryKey: ['student', 'me'],
    queryFn: async () => (await api.get(ENDPOINTS.STUDENT_PORTAL.ME)).data,
    select: (raw) => adaptStudentProfile(raw, 'student.portal.me'),
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });

  const attendanceQuery = useQuery<StudentPortalAttendanceRow[]>({
    queryKey: ['student', 'attendance'],
    queryFn: async () => (await api.get(ENDPOINTS.STUDENT_PORTAL.ATTENDANCE)).data,
    select: (raw) => adaptStudentPortalAttendanceRows(raw, 'student.portal.attendance'),
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });

  const odQuery = useQuery<StudentODRequest[]>({
    queryKey: ['student', 'od-requests'],
    queryFn: async () => (await api.get(ENDPOINTS.STUDENT_PORTAL.OD_REQUESTS)).data,
    select: (raw) => adaptStudentODRequests(raw, 'student.portal.od-requests'),
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });

  const overall = useMemo(() => {
    const rows = attendanceQuery.data ?? [];
    if (!rows.length) return 0;
    return Math.round(rows.reduce((sum, row) => sum + row.percentage, 0) / rows.length);
  }, [attendanceQuery.data]);

  const ltpSubjects = useMemo<LTPSubjectBreakdown[]>(() => {
    const rows = attendanceQuery.data ?? [];
    if (!rows.length) return [];

    // TODO(api): Replace this fallback mapping when student attendance response includes
    // dedicated L/T/P fields such as lecture_count/tutorial_count/practical_count.
    return rows.map((row) => {
      const hasLtpFields =
        row.lecture_count !== undefined &&
        row.lecture_attended !== undefined &&
        row.tutorial_count !== undefined &&
        row.tutorial_attended !== undefined &&
        row.practical_count !== undefined &&
        row.practical_attended !== undefined;

      if (hasLtpFields) {
        const lectureTotal = row.lecture_count ?? 0;
        const lectureAttended = row.lecture_attended ?? 0;
        const tutorialTotal = row.tutorial_count ?? 0;
        const tutorialAttended = row.tutorial_attended ?? 0;
        const practicalTotal = row.practical_count ?? 0;
        const practicalAttended = row.practical_attended ?? 0;

        const lecturePercentage = lectureTotal > 0 ? (lectureAttended / lectureTotal) * 100 : 0;
        const tutorialPercentage = tutorialTotal > 0 ? (tutorialAttended / tutorialTotal) * 100 : 0;
        const practicalPercentage = practicalTotal > 0 ? (practicalAttended / practicalTotal) * 100 : 0;

        return {
          subject: row.subject_name,
          lecture: {
            attended: lectureAttended,
            total: lectureTotal,
            percentage: lecturePercentage,
          },
          tutorial: {
            attended: tutorialAttended,
            total: tutorialTotal,
            percentage: tutorialPercentage,
          },
          practical: {
            attended: practicalAttended,
            total: practicalTotal,
            percentage: practicalPercentage,
          },
        };
      }

      return {
        subject: row.subject_name,
        pendingApiField: true,
        lecture: {
          attended: row.attended,
          total: row.total,
          percentage: row.percentage,
          pendingApiField: true,
        },
        tutorial: {
          attended: row.attended,
          total: row.total,
          percentage: row.percentage,
          pendingApiField: true,
        },
        practical: {
          attended: row.attended,
          total: row.total,
          percentage: row.percentage,
          pendingApiField: true,
        },
      };
    });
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
        <DataTable<AttendanceTableRow>
          loading={attendanceQuery.isLoading}
          data={(attendanceQuery.data ?? []) as AttendanceTableRow[]}
          columns={[
            { key: 'subject_name', header: 'Subject' },
            {
              key: 'attended',
              header: 'Sessions',
              render: (row: AttendanceTableRow) => `${row.attended}/${row.total}`,
            },
            {
              key: 'percentage',
              header: 'Attendance %',
              render: (row: AttendanceTableRow) => `${row.percentage}%`,
            },
            {
              key: 'eligibility',
              header: 'Status',
              render: (row: AttendanceTableRow) => <Badge variant={row.eligibility ?? 'pending'} />,
            },
          ]}
          emptyMessage="No attendance data available"
        />
      </GlassCard>

      <GlassCard className="p-4">
        <div className="flex items-center justify-between mb-4">
          <h3 className="font-sora font-semibold text-primary">R22 L/T/P Breakdown</h3>
          <span className="text-xs px-2 py-1 rounded border border-amber-300/40 bg-amber-500/10 text-amber-200">
            pending API field
          </span>
        </div>
        <LTPBreakdown
          subjects={ltpSubjects}
          loading={attendanceQuery.isLoading}
          emptyMessage="No attendance rows available to map into L/T/P split yet."
          compact
        />
      </GlassCard>

      <GlassCard className="p-0 overflow-hidden">
        <div className="p-4 border-b border-white/10">
          <h3 className="font-sora font-semibold text-primary">OD Requests</h3>
        </div>
        <DataTable<OdTableRow>
          loading={odQuery.isLoading}
          data={(odQuery.data ?? []) as OdTableRow[]}
          columns={[
            { key: 'event_name', header: 'Event' },
            {
              key: 'status',
              header: 'Status',
              render: (row: OdTableRow) => <Badge variant={row.status === 'approved' ? 'eligible' : row.status === 'rejected' ? 'barred' : 'pending'} label={row.status} />,
            },
            { key: 'requested_at', header: 'Requested At' },
          ]}
          emptyMessage="No OD requests yet"
        />
      </GlassCard>
    </div>
  );
}
