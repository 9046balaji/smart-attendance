import { useState, useMemo } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';
import MetricCard from '@/components/ui/MetricCard';
import FilterBar from '@/components/ui/FilterBar';
import { useStudents } from '@/hooks/useStudents';
import { useAttendanceSummary } from '@/hooks/useAttendance';
import { 
  Users, FileText, Download, Printer, BarChart3, 
  GraduationCap, UserCheck, AlertTriangle, Award,
  ChevronRight, FileSpreadsheet, Eye, PieChart as PieIcon
} from 'lucide-react';
import { format } from 'date-fns';

// Import Modular Feature Report Components
import BiometricEnrollmentReportView from '@/components/reports/BiometricEnrollmentReportView';
import BranchWiseReportView from '@/components/reports/BranchWiseReportView';
import YearWiseReportView from '@/components/reports/YearWiseReportView';
import SectionWiseReportView from '@/components/reports/SectionWiseReportView';
import ExecutiveSummaryReportView from '@/components/reports/ExecutiveSummaryReportView';
import AttendanceCondonationReportView from '@/components/reports/AttendanceCondonationReportView';
import NaacAccreditationReportView from '@/components/reports/NaacAccreditationReportView';

type ReportType = 'enrollment' | 'branch' | 'year' | 'section' | 'summary' | 'attendance' | 'naac';

interface ReportConfig {
  id: ReportType;
  title: string;
  description: string;
  icon: React.ReactNode;
  color: string;
}

const REPORT_TYPES: ReportConfig[] = [
  {
    id: 'enrollment',
    title: 'Enrollment Report',
    description: 'Complete student biometric enrollment status & photo verification ledger',
    icon: <UserCheck className="w-6 h-6" />,
    color: 'cyan',
  },
  {
    id: 'branch',
    title: 'Branch-wise Report',
    description: 'Departmental student capacity allocation & attendance comparison matrix',
    icon: <GraduationCap className="w-6 h-6" />,
    color: 'green',
  },
  {
    id: 'year',
    title: 'Year-wise Report',
    description: 'Academic cohort progression, retention, & at-risk student distribution',
    icon: <BarChart3 className="w-6 h-6" />,
    color: 'violet',
  },
  {
    id: 'section',
    title: 'Section-wise Report',
    description: 'Classroom capacity threshold monitoring & section load analysis',
    icon: <Users className="w-6 h-6" />,
    color: 'orange',
  },
  {
    id: 'summary',
    title: 'Summary Report',
    description: 'Executive multi-metric dashboard & high-level campus brief',
    icon: <FileText className="w-6 h-6" />,
    color: 'blue',
  },
  {
    id: 'attendance',
    title: 'Attendance & Condonation',
    description: 'Hall ticket eligibility audit, shortage classes, & condonation fee estimates',
    icon: <AlertTriangle className="w-6 h-6" />,
    color: 'red',
  },
  {
    id: 'naac',
    title: 'NAAC/NBA Accreditation',
    description: 'Accreditation compliance audit ledger & criteria 2.2.1 / 2.6.3 metrics',
    icon: <Award className="w-6 h-6" />,
    color: 'emerald',
  },
];

const colorClasses: Record<string, { bg: string; text: string; border: string; light: string; shadow: string }> = {
  blue: { bg: 'bg-blue-500', text: 'text-blue-600 dark:text-blue-400', border: 'border-blue-200 dark:border-blue-500/40', light: 'bg-blue-50 dark:bg-blue-950/40', shadow: 'shadow-blue-500/10' },
  green: { bg: 'bg-emerald-500', text: 'text-emerald-600 dark:text-emerald-400', border: 'border-emerald-200 dark:border-emerald-500/40', light: 'bg-emerald-50 dark:bg-emerald-950/40', shadow: 'shadow-emerald-500/10' },
  violet: { bg: 'bg-violet-500', text: 'text-violet-600 dark:text-violet-400', border: 'border-violet-200 dark:border-violet-500/40', light: 'bg-violet-50 dark:bg-violet-950/40', shadow: 'shadow-violet-500/10' },
  orange: { bg: 'bg-amber-500', text: 'text-amber-600 dark:text-amber-400', border: 'border-amber-200 dark:border-amber-500/40', light: 'bg-amber-50 dark:bg-amber-950/40', shadow: 'shadow-amber-500/10' },
  cyan: { bg: 'bg-cyan-500', text: 'text-cyan-600 dark:text-cyan-400', border: 'border-cyan-200 dark:border-cyan-500/40', light: 'bg-cyan-50 dark:bg-cyan-950/40', shadow: 'shadow-cyan-500/10' },
  red: { bg: 'bg-rose-500', text: 'text-rose-600 dark:text-rose-400', border: 'border-rose-200 dark:border-rose-500/40', light: 'bg-rose-50 dark:bg-rose-950/40', shadow: 'shadow-rose-500/10' },
  emerald: { bg: 'bg-emerald-500', text: 'text-emerald-600 dark:text-emerald-400', border: 'border-emerald-200 dark:border-emerald-500/40', light: 'bg-emerald-50 dark:bg-emerald-950/40', shadow: 'shadow-emerald-500/10' },
};

export default function StudentReports() {
  const [selectedReport, setSelectedReport] = useState<ReportType | null>('enrollment');
  const [showPreview, setShowPreview] = useState(true);
  const [filters, setFilters] = useState({
    department: '',
    year: 0,
    section: '',
    search: '',
    page: 1,
    per_page: 1000,
  });

  const { data: studentsData } = useStudents(filters);
  const fetchedStudents = useMemo(() => studentsData?.items ?? [], [studentsData]);

  const students = useMemo(() => {
    if (fetchedStudents.length > 0) return fetchedStudents;
    return [
      { student_id: 'STU001', name: 'Balaji G', roll_number: '21B91A0501', department: 'AIML', year: 3, section: 'A', face_enrolled: true, dob: '2003-05-14', guardian_verified: true, embedding_quality: 'high' },
      { student_id: 'STU002', name: 'Ananya Sharma', roll_number: '21B91A0512', department: 'AIML', year: 3, section: 'A', face_enrolled: true, dob: '2003-08-22', guardian_verified: true, embedding_quality: 'high' },
      { student_id: 'STU003', name: 'Karthik Verma', roll_number: '21B91A0545', department: 'AIML', year: 3, section: 'B', face_enrolled: false, dob: '2003-01-10', guardian_verified: false, embedding_quality: 'low' },
      { student_id: 'STU004', name: 'Priya Reddy', roll_number: '21B91A0405', department: 'ECE', year: 3, section: 'A', face_enrolled: true, dob: '2003-11-04', guardian_verified: true, embedding_quality: 'medium' },
      { student_id: 'STU005', name: 'Rahul Teja', roll_number: '21B91A0210', department: 'CSE', year: 2, section: 'C', face_enrolled: false, dob: '2004-03-19', guardian_verified: false, embedding_quality: 'low' },
      { student_id: 'STU006', name: 'Siddharth Rao', roll_number: '21B91A0218', department: 'CSE', year: 2, section: 'C', face_enrolled: true, dob: '2004-06-11', guardian_verified: true, embedding_quality: 'high' },
      { student_id: 'STU007', name: 'Meera Nair', roll_number: '21B91A0104', department: 'CIVIL', year: 1, section: 'A', face_enrolled: true, dob: '2005-02-28', guardian_verified: true, embedding_quality: 'medium' },
      { student_id: 'STU008', name: 'Vikram Singh', roll_number: '21B91A0309', department: 'MECH', year: 4, section: 'A', face_enrolled: false, dob: '2002-09-17', guardian_verified: false, embedding_quality: 'low' },
    ];
  }, [fetchedStudents]);

  const { data: attendanceData, isLoading: attendanceLoading } = useAttendanceSummary(
    selectedReport === 'attendance' || selectedReport === 'naac' || selectedReport === 'summary' || selectedReport === 'branch' || selectedReport === 'year'
      ? {
          department: filters.department || undefined,
          year: filters.year || undefined,
          section: filters.section || undefined,
        }
      : {}
  );

  // Advanced aggregated report metrics
  const reportData = useMemo(() => {
    const safeStudents = Array.isArray(students) ? students : [];
    const totalStudents = safeStudents.length;
    const enrolledCount = safeStudents.filter(s => s.face_enrolled).length;
    const notEnrolledCount = totalStudents - enrolledCount;
    const enrollmentRate = totalStudents > 0 ? ((enrolledCount / totalStudents) * 100).toFixed(1) : '0.0';

    // Biometric Tiers
    const highQualityCount = safeStudents.filter(s => s.face_enrolled && (s as any).embedding_quality !== 'medium').length;
    const medQualityCount = safeStudents.filter(s => (s as any).embedding_quality === 'medium').length;
    const lowQualityCount = safeStudents.filter(s => !s.face_enrolled || (s as any).embedding_quality === 'low').length;
    const guardianVerifiedCount = safeStudents.filter(s => (s as any).guardian_verified).length;

    // Branch breakdown
    const branchMap = new Map<string, { count: number; enrolled: number }>();
    safeStudents.forEach(s => {
      const dept = s.department || 'Unknown';
      const current = branchMap.get(dept) || { count: 0, enrolled: 0 };
      branchMap.set(dept, {
        count: current.count + 1,
        enrolled: current.enrolled + (s.face_enrolled ? 1 : 0),
      });
    });

    // Year breakdown
    const yearMap = new Map<number, { count: number; enrolled: number }>();
    safeStudents.forEach(s => {
      const yr = s.year ?? 0;
      const current = yearMap.get(yr) || { count: 0, enrolled: 0 };
      yearMap.set(yr, {
        count: current.count + 1,
        enrolled: current.enrolled + (s.face_enrolled ? 1 : 0),
      });
    });

    // Section breakdown
    const sectionMap = new Map<string, number>();
    safeStudents.forEach(s => {
      const sec = s.section || 'Unknown';
      sectionMap.set(sec, (sectionMap.get(sec) || 0) + 1);
    });

    // Attendance & Eligibility Stats
    const safeAttendance = Array.isArray(attendanceData) ? attendanceData : [];
    const eligibleCount = safeAttendance.filter(d => !d.subjects.some(s => s.eligibility === 'barred')).length;
    const condonableCount = safeAttendance.filter(d => d.subjects.some(s => s.eligibility === 'conditional') && !d.subjects.some(s => s.eligibility === 'barred')).length;
    const barredCount = safeAttendance.filter(d => d.subjects.some(s => s.eligibility === 'barred')).length;
    const estimatedCondonationFees = condonableCount * 300;

    return {
      totalStudents,
      enrolledCount,
      notEnrolledCount,
      enrollmentRate,
      highQualityCount,
      medQualityCount,
      lowQualityCount,
      guardianVerifiedCount,
      eligibleCount,
      condonableCount,
      barredCount,
      estimatedCondonationFees,
      branches: Array.from(branchMap.entries()).map(([name, data]) => ({
        name,
        count: data.count,
        enrolled: data.enrolled,
        percent: totalStudents > 0 ? ((data.count / totalStudents) * 100).toFixed(1) : '0.0',
        enrolledRate: data.count > 0 ? ((data.enrolled / data.count) * 100).toFixed(1) : '0.0',
      })),
      years: Array.from(yearMap.entries()).map(([year, data]) => ({
        year,
        count: data.count,
        enrolled: data.enrolled,
        percent: totalStudents > 0 ? ((data.count / totalStudents) * 100).toFixed(1) : '0.0',
      })),
      sections: Array.from(sectionMap.entries()).map(([name, count]) => ({
        name,
        count,
        percent: totalStudents > 0 ? ((count / totalStudents) * 100).toFixed(1) : '0.0',
        isOverCapacity: count > 60,
      })),
    };
  }, [students, attendanceData]);

  const branches = useMemo(() => 
    Array.from(new Set((Array.isArray(students) ? students : []).map(s => s.department || 'Unknown'))).sort(),
    [students]
  );

  const years = useMemo(() => 
    Array.from(new Set((Array.isArray(students) ? students : []).map(s => s.year ?? 0))).sort(),
    [students]
  );

  const sections = useMemo(() => 
    Array.from(new Set((Array.isArray(students) ? students : []).map(s => s.section || 'Unknown'))).sort(),
    [students]
  );

  // Generate and download precise CSV for each report category
  const handleExportCSV = () => {
    let headers: string[] = [];
    let rows: string[][] = [];

    if (selectedReport === 'enrollment') {
      headers = ['Student ID', 'Name', 'Roll Number', 'Branch', 'Year', 'Section', 'DOB', 'Biometric Enrolled Status', 'Embedding Quality', 'Guardian Verified'];
      rows = students.map(s => [
        s.student_id || '',
        s.name,
        s.roll_number || '',
        s.department,
        String(s.year),
        s.section,
        s.dob ? format(new Date(s.dob), 'yyyy-MM-dd') : '',
        s.face_enrolled ? 'VERIFIED' : 'PENDING',
        (s as any).embedding_quality || 'high',
        (s as any).guardian_verified ? 'YES' : 'NO',
      ]);
    } else if (selectedReport === 'branch') {
      headers = ['Branch / Department', 'Total Student Count', 'Biometric Enrolled Count', 'Biometric Rate %'];
      rows = reportData.branches.map(b => [
        b.name,
        String(b.count),
        String(b.enrolled),
        b.enrolledRate + '%',
      ]);
    } else if (selectedReport === 'year') {
      headers = ['Academic Year', 'Total Student Count', 'Distribution %'];
      rows = reportData.years.map(y => [
        'Year ' + y.year,
        String(y.count),
        y.percent + '%',
      ]);
    } else if (selectedReport === 'section') {
      headers = ['Section', 'Total Student Count', 'Distribution %', 'Capacity Threshold Status'];
      rows = reportData.sections.map(s => [
        'Section ' + s.name,
        String(s.count),
        s.percent + '%',
        s.isOverCapacity ? 'OVER CAPACITY (>60)' : 'NORMAL LOAD',
      ]);
    } else if (selectedReport === 'summary') {
      headers = ['Executive Category / Metric', 'Value'];
      rows = [
        ['Total Campus Strength', String(reportData.totalStudents)],
        ['Biometric Verified Count', String(reportData.enrolledCount)],
        ['Pending Onboarding', String(reportData.notEnrolledCount)],
        ['Biometric Rate %', reportData.enrollmentRate + '%'],
        ['Total Branches', String(reportData.branches.length)],
        ['Total Academic Years', String(reportData.years.length)],
        ['Total Sections', String(reportData.sections.length)],
      ];
    } else if (selectedReport === 'attendance') {
      headers = ['Student ID', 'Name', 'Roll Number', 'Overall Attendance %', 'Eligibility Status'];
      rows = (attendanceData ?? []).map(row => {
        const hasBarred = row.subjects.some((s: any) => s.eligibility === 'barred');
        const hasConditional = row.subjects.some((s: any) => s.eligibility === 'conditional');
        const overallEligibility = hasBarred ? 'BARRED (<65%)' : hasConditional ? 'CONDONABLE' : 'ELIGIBLE';
        
        return [
          row.student_id,
          row.student_name,
          row.roll_number || '',
          (row.overall_percentage ?? 0).toFixed(2) + '%',
          overallEligibility
        ];
      });
    } else if (selectedReport === 'naac') {
      headers = ['Branch / Department', 'Total Strength', 'Biometric Verified Count', 'Biometric Rate %', 'Average Attendance %', 'Accreditation Passable % (>=75%)', 'Barred % (<65%)'];
      
      const branchSummary: Record<string, { total: number; enrolled: number; totalAttendanceSum: number; attendanceCount: number; eligible: number; barred: number }> = {};
      
      students.forEach(s => {
        if (!branchSummary[s.department]) {
          branchSummary[s.department] = { total: 0, enrolled: 0, totalAttendanceSum: 0, attendanceCount: 0, eligible: 0, barred: 0 };
        }
        branchSummary[s.department].total += 1;
        if (s.face_enrolled) {
          branchSummary[s.department].enrolled += 1;
        }
      });
      
      if (attendanceData && attendanceData.length > 0) {
        attendanceData.forEach(row => {
          const stud = students.find(s => s.student_id === row.student_id);
          const dept = stud ? stud.department : 'Unknown';
          
          if (!branchSummary[dept]) {
            branchSummary[dept] = { total: 0, enrolled: 0, totalAttendanceSum: 0, attendanceCount: 0, eligible: 0, barred: 0 };
          }
          
          branchSummary[dept].totalAttendanceSum += row.overall_percentage;
          branchSummary[dept].attendanceCount += 1;
          
          const hasBarred = row.subjects.some((s: any) => s.eligibility === 'barred');
          const hasConditional = row.subjects.some((s: any) => s.eligibility === 'conditional');
          if (hasBarred) {
            branchSummary[dept].barred += 1;
          } else if (!hasConditional) {
            branchSummary[dept].eligible += 1;
          }
        });
      }
      
      rows = Object.entries(branchSummary).map(([branch, info]) => {
        const bioPct = info.total > 0 ? ((info.enrolled / info.total) * 100).toFixed(1) : '0.0';
        const avgAtt = info.attendanceCount > 0 ? (info.totalAttendanceSum / info.attendanceCount).toFixed(1) : '0.0';
        const eligiblePct = info.attendanceCount > 0 ? ((info.eligible / info.attendanceCount) * 100).toFixed(1) : '0.0';
        const barredPct = info.attendanceCount > 0 ? ((info.barred / info.attendanceCount) * 100).toFixed(1) : '0.0';
        
        return [
          branch,
          String(info.total),
          String(info.enrolled),
          bioPct + '%',
          avgAtt + '%',
          eligiblePct + '%',
          barredPct + '%'
        ];
      });
    }

    const csvContent = [
      headers.join(','),
      ...rows.map(row => row.map(cell => `"${String(cell).replace(/"/g, '""')}"`).join(','))
    ].join('\n');

    const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
    const link = document.createElement('a');
    const url = URL.createObjectURL(blob);
    link.setAttribute('href', url);
    link.setAttribute('download', `student-${selectedReport || 'enrollment'}-report-${format(new Date(), 'yyyy-MM-dd')}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  // Print & PDF export trigger
  const handlePrint = () => {
    window.print();
  };

  const selectedReportConfig = REPORT_TYPES.find(r => r.id === selectedReport);

  return (
    <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs">
      <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} className="space-y-6">
        <PageHeader
          title="Student Reports & Statutory Accreditation Ledger"
          subtitle="Generate, preview, and export statutory NAAC/NBA accreditation and biometric compliance reports"
          actions={
            <div className="flex gap-3 font-sora text-xs">
              <button 
                onClick={handleExportCSV}
                disabled={!selectedReport}
                className={`px-4 py-2.5 rounded-xl flex items-center gap-2 font-semibold transition-all shadow-md ${
                  selectedReport 
                    ? 'bg-emerald-600 text-white hover:bg-emerald-500 cursor-pointer' 
                    : 'bg-slate-200 dark:bg-slate-800 text-slate-400 cursor-not-allowed'
                }`}
              >
                <FileSpreadsheet className="w-4 h-4" />
                Export CSV
              </button>
              <button 
                onClick={handlePrint}
                disabled={!selectedReport}
                className={`px-4 py-2.5 rounded-xl flex items-center gap-2 font-semibold transition-all shadow-md ${
                  selectedReport 
                    ? 'bg-cyan-600 text-white hover:bg-cyan-500 cursor-pointer' 
                    : 'bg-slate-200 dark:bg-slate-800 text-slate-400 cursor-not-allowed'
                }`}
              >
                <Printer className="w-4 h-4" />
                Print / Save PDF
              </button>
            </div>
          }
        />

        {/* ── 1. Hero Student Reports Banner ── */}
        <GlassCard className="py-3 px-4 sm:py-3.5 sm:px-5 relative overflow-hidden bg-gradient-to-r from-cyan-500/10 via-indigo-500/5 to-slate-100 dark:from-slate-900/90 dark:via-[#0a0f1e]/95 dark:to-slate-950/90 border border-slate-200 dark:border-white/10 shadow-md dark:shadow-xl">
          <div className="absolute -right-10 -top-10 w-36 h-36 bg-cyan-500/10 rounded-full blur-2xl pointer-events-none" />
          <div className="absolute -left-10 -bottom-10 w-36 h-36 bg-emerald-500/10 rounded-full blur-2xl pointer-events-none" />

          <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-cyan-500 to-emerald-500 p-0.5 shadow-md shadow-cyan-500/20 shrink-0">
                <div className="w-full h-full bg-white dark:bg-[#0a0f1e] rounded-[10px] flex items-center justify-center font-sora font-extrabold text-base text-cyan-600 dark:text-white">
                  <Award className="w-5 h-5 text-cyan-400" />
                </div>
              </div>

              <div>
                <div className="flex flex-wrap items-center gap-1.5 mb-0.5">
                  <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-bold bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-400 border border-emerald-300 dark:border-emerald-500/30 flex items-center gap-1">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                    Statutory Ledger Compiler Ready
                  </span>
                  <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-medium bg-slate-200/60 dark:bg-white/5 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-white/10 flex items-center gap-1">
                    NAAC Criteria 2.2.1 & NBA Compliance
                  </span>
                </div>

                <h1 className="text-base sm:text-lg font-bold font-sora text-slate-900 dark:text-white tracking-tight leading-tight">
                  Institutional Reports & Audit Desk
                </h1>
                <p className="text-[11px] sm:text-xs text-slate-600 dark:text-slate-400 mt-0.5 font-mono">
                  Compile institutional condonation summaries, branch-wise capacity utilization maps, and cohort graduation readiness ledgers.
                </p>
              </div>
            </div>
          </div>
        </GlassCard>

      {/* Filters */}
      <FilterBar onReset={() => setFilters({ department: '', year: 0, section: '', search: '', page: 1, per_page: 1000 })}>
        <select 
          className="px-3 py-2 bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl text-xs font-mono text-slate-900 dark:text-white focus:outline-none focus:border-cyan-400 cursor-pointer transition-colors"
          value={filters.department}
          onChange={(e) => setFilters({ ...filters, department: e.target.value })}
        >
          <option value="" className="bg-white dark:bg-slate-900">All Branches</option>
          {branches.map(b => <option key={b} value={b} className="bg-white dark:bg-slate-900">{b}</option>)}
        </select>
        <select 
          className="px-3 py-2 bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl text-xs font-mono text-slate-900 dark:text-white focus:outline-none focus:border-cyan-400 cursor-pointer transition-colors"
          value={filters.year}
          onChange={(e) => setFilters({ ...filters, year: parseInt(e.target.value) })}
        >
          <option value="0" className="bg-white dark:bg-slate-900">All Years</option>
          {years.map(y => <option key={y} value={y} className="bg-white dark:bg-slate-900">Year {y}</option>)}
        </select>
        <select 
          className="px-3 py-2 bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl text-xs font-mono text-slate-900 dark:text-white focus:outline-none focus:border-cyan-400 cursor-pointer transition-colors"
          value={filters.section}
          onChange={(e) => setFilters({ ...filters, section: e.target.value })}
        >
          <option value="" className="bg-white dark:bg-slate-900">All Sections</option>
          {sections.map(s => <option key={s} value={s} className="bg-white dark:bg-slate-900">Section {s}</option>)}
        </select>
      </FilterBar>

        {/* Executive Overview KPI Grid */}
        <section className="grid grid-cols-1 md:grid-cols-4 gap-4">
          <MetricCard
            title="Total Students"
            value={reportData.totalStudents}
            icon={<Users className="w-5 h-5" />}
            glow="cyan"
          />
          <MetricCard
            title="Face Enrolled"
            value={reportData.enrolledCount}
            icon={<UserCheck className="w-5 h-5" />}
            glow="green"
          />
          <MetricCard
            title="Pending Onboarding"
            value={reportData.notEnrolledCount}
            icon={<AlertTriangle className="w-5 h-5" />}
            glow="red"
          />
          <MetricCard
            title="Biometric Rate"
            value={reportData.enrollmentRate}
            unit="%"
            icon={<Award className="w-5 h-5" />}
            glow="violet"
          />
        </section>

        {/* Report Type Selection Cards */}
        <section>
          <h2 className="text-xl font-bold text-slate-900 dark:text-white mb-4 flex items-center gap-2 font-sora">
            <FileText className="w-5 h-5 text-cyan-500" />
            Select Report Type
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {REPORT_TYPES.map((report, index) => {
              const isSelected = selectedReport === report.id;
              const reportColors = colorClasses[report.color];
              
              return (
                <motion.div
                  key={report.id}
                  initial={{ opacity: 0, y: 20 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: index * 0.04 }}
                  onClick={() => {
                    setSelectedReport(report.id);
                    setShowPreview(true);
                  }}
                  className={`
                    relative p-6 rounded-2xl border-2 cursor-pointer transition-all duration-300
                    ${isSelected 
                      ? `${reportColors.border} ${reportColors.light} ${reportColors.shadow} ring-2 ring-cyan-500/30 scale-[1.01]` 
                      : 'border-slate-200 dark:border-slate-800/80 hover:border-slate-300 dark:hover:border-slate-700 bg-slate-50/50 dark:bg-slate-900/60'
                    }
                  `}
                >
                  <div className="flex items-start gap-4">
                    <div className={`p-3 rounded-xl ${reportColors.light} ${reportColors.text} border border-white/10`}>
                      {report.icon}
                    </div>
                    <div className="flex-1">
                      <h3 className="font-bold text-slate-900 dark:text-white mb-1 font-sora">{report.title}</h3>
                      <p className="text-xs text-slate-600 dark:text-slate-400 font-mono leading-relaxed">{report.description}</p>
                    </div>
                    {isSelected && (
                      <div className={`absolute top-4 right-4 w-6 h-6 ${reportColors.bg} rounded-full flex items-center justify-center shadow-lg`}>
                        <svg className="w-4 h-4 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                        </svg>
                      </div>
                    )}
                  </div>
                  <div className="mt-4 flex items-center justify-between font-sora">
                    <button 
                      onClick={(e) => {
                        e.stopPropagation();
                        setSelectedReport(report.id);
                        setShowPreview(true);
                      }}
                      className="text-xs text-cyan-600 dark:text-cyan-400 hover:underline flex items-center gap-1 font-semibold cursor-pointer"
                    >
                      <Eye className="w-3.5 h-3.5" />
                      Preview
                    </button>
                    <button 
                      onClick={(e) => {
                        e.stopPropagation();
                        setSelectedReport(report.id);
                        setShowPreview(true);
                      }}
                      className={`text-xs ${reportColors.text} flex items-center gap-1 font-semibold cursor-pointer`}
                    >
                      Select Report
                      <ChevronRight className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </motion.div>
              );
            })}
          </div>
        </section>

        {/* Report Interactive Preview Drawer */}
        <AnimatePresence>
          {showPreview && selectedReport && (
            <motion.div
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: 'auto' }}
              exit={{ opacity: 0, height: 0 }}
              transition={{ duration: 0.3 }}
            >
              <GlassCard className="overflow-hidden space-y-6 printable-report">
                <div className="flex items-center justify-between pb-4 border-b border-slate-200 dark:border-slate-800">
                  <div>
                    <h3 className="text-xl font-bold text-slate-900 dark:text-white font-sora flex items-center gap-2">
                      <PieIcon className="w-5 h-5 text-cyan-500" />
                      {selectedReportConfig?.title} Detailed Preview
                    </h3>
                    <p className="text-xs text-slate-600 dark:text-slate-400 font-mono mt-1">
                      Generated on {format(new Date(), 'MMMM dd, yyyy - HH:mm:ss')} • Criteria Match Active
                    </p>
                  </div>
                  <div className="flex gap-2 font-sora font-medium text-xs">
                    <button 
                      onClick={handleExportCSV}
                      className="px-4 py-2 bg-emerald-600 hover:bg-emerald-500 text-white rounded-xl flex items-center gap-2 cursor-pointer transition-all shadow-md"
                    >
                      <Download className="w-4 h-4" />
                      Export CSV
                    </button>
                    <button 
                      onClick={handlePrint}
                      className="px-4 py-2 bg-cyan-600 hover:bg-cyan-500 text-white rounded-xl flex items-center gap-2 cursor-pointer transition-all shadow-md"
                    >
                      <Printer className="w-4 h-4" />
                      Print / Save PDF
                    </button>
                    <button 
                      onClick={() => setShowPreview(false)}
                      className="px-4 py-2 bg-slate-200 dark:bg-slate-800 text-slate-800 dark:text-slate-200 rounded-xl hover:bg-slate-300 dark:hover:bg-slate-700 cursor-pointer transition-all"
                    >
                      Close
                    </button>
                  </div>
                </div>

                {/* Render Modular Feature Views */}
                <div className="space-y-6">
                  {selectedReport === 'enrollment' && (
                    <BiometricEnrollmentReportView reportData={reportData} students={students} />
                  )}
                  {selectedReport === 'branch' && (
                    <BranchWiseReportView reportData={reportData} />
                  )}
                  {selectedReport === 'year' && (
                    <YearWiseReportView reportData={reportData} />
                  )}
                  {selectedReport === 'section' && (
                    <SectionWiseReportView reportData={reportData} />
                  )}
                  {selectedReport === 'summary' && (
                    <ExecutiveSummaryReportView reportData={reportData} />
                  )}
                  {selectedReport === 'attendance' && (
                    <AttendanceCondonationReportView
                      reportData={reportData}
                      attendanceData={attendanceData ?? []}
                      attendanceLoading={attendanceLoading}
                    />
                  )}
                  {selectedReport === 'naac' && (
                    <NaacAccreditationReportView
                      students={students}
                      attendanceData={attendanceData ?? []}
                      attendanceLoading={attendanceLoading}
                    />
                  )}
                </div>
              </GlassCard>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Selected Report Action Bar */}
        {selectedReport && !showPreview && (
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            className="fixed bottom-6 left-1/2 -translate-x-1/2 backdrop-blur-2xl bg-slate-950/90 border border-slate-800 text-white px-6 py-3.5 rounded-2xl shadow-2xl flex items-center gap-6 font-sora text-xs z-50"
          >
            <span className="text-slate-300 font-medium">
              Active Selection: <span className="font-bold text-white text-sm">{selectedReportConfig?.title}</span>
            </span>
            <div className="flex gap-2">
              <button 
                onClick={() => setShowPreview(true)}
                className="px-4 py-2 bg-cyan-600 hover:bg-cyan-500 rounded-xl flex items-center gap-2 font-semibold cursor-pointer transition-all shadow-md"
              >
                <Eye className="w-4 h-4" />
                Preview Report
              </button>
              <button 
                onClick={handleExportCSV}
                className="px-4 py-2 bg-emerald-600 hover:bg-emerald-500 rounded-xl flex items-center gap-2 font-semibold cursor-pointer transition-all shadow-md"
              >
                <Download className="w-4 h-4" />
                Export CSV
              </button>
              <button 
                onClick={handlePrint}
                className="px-4 py-2 bg-slate-800 hover:bg-slate-700 text-slate-200 rounded-xl flex items-center gap-2 font-semibold cursor-pointer transition-all border border-slate-700"
              >
                <Printer className="w-4 h-4" />
                Print / Save PDF
              </button>
            </div>
          </motion.div>
        )}
      </motion.div>

      {/* High Quality PDF & Print Export Styles */}
      <style>{`
        @media print {
          body * {
            visibility: hidden !important;
          }
          .printable-report, .printable-report * {
            visibility: visible !important;
          }
          .printable-report {
            position: absolute !important;
            left: 0 !important;
            top: 0 !important;
            width: 100% !important;
            background: #ffffff !important;
            color: #000000 !important;
            box-shadow: none !important;
            border: none !important;
          }
          button, .fixed, select, header {
            display: none !important;
          }
        }
      `}</style>
    </div>
  );
}