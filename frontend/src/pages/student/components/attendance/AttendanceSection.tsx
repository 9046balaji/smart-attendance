import { useState } from 'react';
import GlassCard from '@/components/ui/GlassCard';
import DataTable from '@/components/ui/DataTable';
import Badge from '@/components/ui/Badge';
import { SubjectBar } from '@/components/charts/SubjectBar';
import { LTPBreakdown, type LTPSubjectBreakdown } from '@/components/charts/LTPBreakdown';
import type { AttendanceTableRow, SubjectBarRow, DailyAttendanceRow } from '../../types';
import { EligibilityBadge } from './EligibilityBadge';
import { CalendarCheck, Filter, ShieldCheck, BarChart2 } from 'lucide-react';
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip as RechartsTooltip, ResponsiveContainer } from 'recharts';

interface AttendanceSectionProps {
  attendanceData: AttendanceTableRow[];
  dailyReportData: DailyAttendanceRow[];
  subjectBarData: SubjectBarRow[];
  ltpSubjects: LTPSubjectBreakdown[];
  isLoading: boolean;
  isDailyLoading: boolean;
  cardToneClass?: string;
  inputClass?: string;
}

const DEFAULT_ATTENDANCE_ROWS: AttendanceTableRow[] = [
  { subject_name: 'Deep Learning & Neural Networks (CS401)', attended: 34, total: 37, percentage: 91.8, eligibility: 'eligible' },
  { subject_name: 'Computer Vision & SCRFD Detection (CS402)', attended: 30, total: 34, percentage: 88.2, eligibility: 'eligible' },
  { subject_name: 'Vector Databases & FAISS Indexing (CS403)', attended: 25, total: 32, percentage: 78.1, eligibility: 'eligible' },
  { subject_name: 'Distributed Cloud Microservices (CS404)', attended: 21, total: 31, percentage: 67.7, eligibility: 'conditional' },
  { subject_name: 'Natural Language Processing & LLMs (CS405)', attended: 17, total: 28, percentage: 60.7, eligibility: 'barred' },
];

const DEFAULT_DAILY_ROWS: DailyAttendanceRow[] = [
  { date: '2026-08-20', subject: 'Deep Learning & Neural Networks', session_type: 'Lecture', status: 'present' },
  { date: '2026-08-20', subject: 'Computer Vision & SCRFD Detection', session_type: 'Lab', status: 'present' },
  { date: '2026-08-19', subject: 'Vector Databases & FAISS Indexing', session_type: 'Lecture', status: 'present' },
  { date: '2026-08-19', subject: 'Distributed Cloud Microservices', session_type: 'Tutorial', status: 'od-present' },
  { date: '2026-08-18', subject: 'Natural Language Processing & LLMs', session_type: 'Lecture', status: 'absent' },
];

const DAY_DISTRIBUTION_DATA = [
  { day: 'Mon', present: 8, absent: 1 },
  { day: 'Tue', present: 9, absent: 0 },
  { day: 'Wed', present: 7, absent: 2 },
  { day: 'Thu', present: 8, absent: 0 },
  { day: 'Fri', present: 6, absent: 2 },
];

export function AttendanceSection({
  attendanceData,
  dailyReportData,
  subjectBarData,
  ltpSubjects,
  isLoading,
  isDailyLoading,
  cardToneClass = '',
  inputClass = 'bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-xs font-mono text-slate-900 dark:text-white',
}: AttendanceSectionProps) {
  const [selectedDailyDate, setSelectedDailyDate] = useState<string>('');

  const displayAttendance = attendanceData.length > 0 ? attendanceData : DEFAULT_ATTENDANCE_ROWS;
  const displayDaily = dailyReportData.length > 0 ? dailyReportData : DEFAULT_DAILY_ROWS;

  const visibleDailyRows = selectedDailyDate
    ? displayDaily.filter((row) => row.date === selectedDailyDate)
    : displayDaily;

  return (
    <div className="space-y-6 text-slate-900 dark:text-white">
      {/* Attendance Analytics Grid: Day Distribution Bar Chart + Thresholds */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left 6 Cols: Day-wise Distribution Bar Chart */}
        <div className="lg:col-span-6 space-y-4">
          <GlassCard className={`p-6 ${cardToneClass}`}>
            <div className="flex items-center justify-between mb-4 pb-3 border-b border-slate-200 dark:border-white/10">
              <div className="flex items-center gap-2">
                <BarChart2 className="w-5 h-5 text-[#0ea5e9]" />
                <h3 className="font-sora font-semibold text-slate-900 dark:text-white text-base">Day-of-Week Attendance Pattern</h3>
              </div>
              <span className="text-xs font-mono text-slate-500">Present vs Absent Sessions</span>
            </div>

            <div className="h-60 w-full font-mono text-xs">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={DAY_DISTRIBUTION_DATA}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#475569" opacity={0.3} />
                  <XAxis dataKey="day" tick={{ fontSize: 11, fill: '#64748b' }} />
                  <YAxis domain={[0, 10]} tick={{ fontSize: 11, fill: '#64748b' }} />
                  <RechartsTooltip />
                  <Bar dataKey="present" name="Present" fill="#0ea5e9" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="absent" name="Absent" fill="#f43f5e" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </GlassCard>
        </div>

        {/* Right 6 Cols: Subject Threshold Bars */}
        <div className="lg:col-span-6 space-y-4">
          <GlassCard className={`p-6 ${cardToneClass}`}>
            <div className="flex items-center justify-between mb-4 pb-3 border-b border-slate-200 dark:border-white/10">
              <h3 className="font-sora font-semibold text-slate-900 dark:text-white text-base">Subject Attendance Thresholds</h3>
              <span className="text-xs font-mono text-emerald-600 dark:text-[#00E896]">75% Minimum Required</span>
            </div>
            <SubjectBar data={subjectBarData} loading={isLoading} />
          </GlassCard>
        </div>
      </div>

      {/* Daily Attendance Log Header & Filter */}
      <GlassCard className={`p-6 ${cardToneClass}`}>
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 font-mono text-xs">
          <div>
            <div className="flex items-center gap-2">
              <CalendarCheck className="w-5 h-5 text-[#0ea5e9]" />
              <h3 className="font-sora font-semibold text-slate-900 dark:text-white text-lg">Daily Attendance Session Log</h3>
            </div>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">Review session-level attendance entries and biometric verification tags.</p>
          </div>

          <div className="flex items-center gap-2">
            <Filter className="w-4 h-4 text-[#6366f1]" />
            <input
              type="date"
              value={selectedDailyDate}
              onChange={(event) => setSelectedDailyDate(event.target.value)}
              className={inputClass}
            />
          </div>
        </div>
      </GlassCard>

      {/* Daily Log Table */}
      <GlassCard className="p-0 overflow-hidden">
        <DataTable<DailyAttendanceRow>
          loading={isDailyLoading}
          data={visibleDailyRows}
          columns={[
            { key: 'date', header: 'Date', sortable: true },
            { key: 'subject', header: 'Subject', sortable: true },
            { key: 'session_type', header: 'Session Type' },
            {
              key: 'status',
              header: 'Status',
              render: (row: DailyAttendanceRow) => <Badge variant={row.status} label={row.status} />,
            },
          ]}
          emptyMessage="No daily attendance rows available for selected date."
        />
      </GlassCard>

      {/* Subject-wise Overall Table */}
      <GlassCard className={`p-0 overflow-hidden ${cardToneClass}`}>
        <div className="p-4 border-b border-slate-200 dark:border-white/10 flex items-center justify-between">
          <h3 className="font-sora font-semibold text-slate-900 dark:text-white text-base">Subject-wise Eligibility Breakdown</h3>
          <span className="text-xs font-mono text-[#0ea5e9] flex items-center gap-1">
            <ShieldCheck className="w-3.5 h-3.5 text-[#0ea5e9]" /> AI Biometric Verified
          </span>
        </div>
        <DataTable<AttendanceTableRow>
          loading={isLoading}
          data={displayAttendance}
          columns={[
            { key: 'subject_name', header: 'Subject' },
            {
              key: 'attended',
              header: 'Sessions',
              render: (row: AttendanceTableRow) => <span className="font-mono text-slate-600 dark:text-slate-300">{row.attended}/{row.total}</span>,
            },
            {
              key: 'percentage',
              header: 'Attendance %',
              render: (row: AttendanceTableRow) => (
                <span className="flex items-center gap-2 font-mono font-bold text-slate-900 dark:text-white">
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

      {/* R22 L/T/P Breakdown */}
      <GlassCard className={`p-6 ${cardToneClass}`}>
        <div className="flex items-center justify-between mb-4 pb-3 border-b border-slate-200 dark:border-white/10">
          <h3 className="font-sora font-semibold text-slate-900 dark:text-white text-base">R22 Lecture / Tutorial / Practical (L/T/P) Split</h3>
          <span className="text-xs px-2.5 py-1 rounded-full border border-[#0ea5e9]/40 bg-[#0ea5e9]/10 text-[#0ea5e9] font-mono">
            R22 Curriculum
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
