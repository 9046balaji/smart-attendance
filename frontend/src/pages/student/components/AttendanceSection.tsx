import { useState } from 'react';
import GlassCard from '@/components/ui/GlassCard';
import DataTable from '@/components/ui/DataTable';
import Badge from '@/components/ui/Badge';
import { SubjectBar } from '@/components/charts/SubjectBar';
import { LTPBreakdown, type LTPSubjectBreakdown } from '@/components/charts/LTPBreakdown';
import type { AttendanceTableRow, SubjectBarRow, DailyAttendanceRow } from '../types';
import { EligibilityBadge } from './EligibilityBadge';
import { BookOpen } from 'lucide-react';

interface AttendanceSectionProps {
  attendanceData: AttendanceTableRow[];
  dailyReportData: DailyAttendanceRow[];
  subjectBarData: SubjectBarRow[];
  ltpSubjects: LTPSubjectBreakdown[];
  isLoading: boolean;
  isDailyLoading: boolean;
  cardToneClass: string;
  inputClass: string;
}

export function AttendanceSection({
  attendanceData,
  dailyReportData,
  subjectBarData,
  ltpSubjects,
  isLoading,
  isDailyLoading,
  cardToneClass,
  inputClass,
}: AttendanceSectionProps) {
  const [selectedDailyDate, setSelectedDailyDate] = useState<string>('');

  const visibleDailyRows = selectedDailyDate
    ? dailyReportData.filter((row) => row.date === selectedDailyDate)
    : dailyReportData;

  // UI-10: Empty state when there's no attendance data at all
  if (!isLoading && attendanceData.length === 0) {
    return (
      <div className="flex flex-col items-center gap-3 py-16 text-center">
        <BookOpen className="w-12 h-12 text-muted opacity-40" />
        <p className="text-muted text-sm font-medium">No attendance records yet</p>
        <p className="text-xs text-slate-600">Records will appear once classes begin this semester.</p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <GlassCard className={`p-4 ${cardToneClass}`}>
        <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-3">
          <div>
            <h3 className="font-sora font-semibold text-primary">Daily Attendance Log</h3>
            <p className="text-xs text-muted mt-1">Filter by date to review session-level attendance entries.</p>
          </div>
          <input
            type="date"
            value={selectedDailyDate}
            onChange={(event) => setSelectedDailyDate(event.target.value)}
            className={inputClass}
          />
        </div>
      </GlassCard>

      <DataTable<DailyAttendanceRow>
        loading={isDailyLoading}
        data={visibleDailyRows}
        theme="dark"
        columns={[
          { key: 'date', header: 'Date', sortable: true },
          { key: 'subject', header: 'Subject', sortable: true },
          { key: 'session_type', header: 'Type' },
          {
            key: 'status',
            header: 'Status',
            render: (row: DailyAttendanceRow) => <Badge variant={row.status} label={row.status} />,
          },
        ]}
        emptyMessage="Daily attendance rows are not available yet for this student."
      />

      <GlassCard className={`p-4 ${cardToneClass}`}>
        <div className="flex items-center justify-between mb-3">
          <h3 className="font-sora font-semibold text-primary">Subject Performance</h3>
          <span className="text-xs text-muted">Reference line at 75%</span>
        </div>
        <SubjectBar data={subjectBarData} loading={isLoading} />
      </GlassCard>

      <GlassCard className={`p-0 overflow-hidden ${cardToneClass}`}>
        <div className="p-4 border-b border-white/10">
          <h3 className="font-sora font-semibold text-primary">Subject-wise Attendance</h3>
        </div>
        <DataTable<AttendanceTableRow>
          loading={isLoading}
          data={attendanceData}
          theme="dark"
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
              render: (row: AttendanceTableRow) => (
                <span className="flex items-center gap-2">
                  <span>{row.percentage}%</span>
                  <EligibilityBadge percentage={row.percentage} />
                </span>
              ),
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

      <GlassCard className={`p-4 ${cardToneClass}`}>
        <div className="flex items-center justify-between mb-4">
          <h3 className="font-sora font-semibold text-primary">R22 L/T/P Breakdown</h3>
          <span className="text-xs px-2 py-1 rounded border border-amber-300/40 bg-amber-500/10 text-amber-200">
            pending API field
          </span>
        </div>
        <LTPBreakdown
          subjects={ltpSubjects}
          loading={isLoading}
          emptyMessage="No attendance rows available to map into L/T/P split yet."
          compact
        />
      </GlassCard>
    </div>
  );
}
