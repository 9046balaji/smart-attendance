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
  ChevronRight, FileSpreadsheet, Eye, Loader2
} from 'lucide-react';
import { format } from 'date-fns';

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
    description: 'Complete student enrollment status with biometric details',
    icon: <UserCheck className="w-6 h-6" />,
    color: 'blue',
  },
  {
    id: 'branch',
    title: 'Branch-wise Report',
    description: 'Detailed breakdown by department/branch',
    icon: <GraduationCap className="w-6 h-6" />,
    color: 'green',
  },
  {
    id: 'year',
    title: 'Year-wise Report',
    description: 'Student distribution across academic years',
    icon: <BarChart3 className="w-6 h-6" />,
    color: 'violet',
  },
  {
    id: 'section',
    title: 'Section-wise Report',
    description: 'Section distribution and capacity analysis',
    icon: <Users className="w-6 h-6" />,
    color: 'orange',
  },
  {
    id: 'summary',
    title: 'Summary Report',
    description: 'Comprehensive overview with all key metrics',
    icon: <FileText className="w-6 h-6" />,
    color: 'cyan',
  },
  {
    id: 'attendance',
    title: 'Attendance Report',
    description: 'Student attendance patterns and statistics',
    icon: <AlertTriangle className="w-6 h-6" />,
    color: 'red',
  },
  {
    id: 'naac',
    title: 'NAAC/NBA Accreditation Report',
    description: 'Accreditation compliance audit ledger & metrics (P2-12)',
    icon: <Award className="w-6 h-6" />,
    color: 'emerald',
  },
];

const colorClasses: Record<string, { bg: string; text: string; border: string; light: string }> = {
  blue: { bg: 'bg-blue-500', text: 'text-blue-600', border: 'border-blue-200', light: 'bg-blue-50' },
  green: { bg: 'bg-green-500', text: 'text-green-600', border: 'border-green-200', light: 'bg-green-50' },
  violet: { bg: 'bg-violet-500', text: 'text-violet-600', border: 'border-violet-200', light: 'bg-violet-50' },
  orange: { bg: 'bg-orange-500', text: 'text-orange-600', border: 'border-orange-200', light: 'bg-orange-50' },
  cyan: { bg: 'bg-cyan-500', text: 'text-cyan-600', border: 'border-cyan-200', light: 'bg-cyan-50' },
  red: { bg: 'bg-red-500', text: 'text-red-600', border: 'border-red-200', light: 'bg-red-50' },
  emerald: { bg: 'bg-emerald-500', text: 'text-emerald-600', border: 'border-emerald-200', light: 'bg-emerald-50' },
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
      { student_id: 'STU001', name: 'Balaji G', roll_number: '21B91A0501', department: 'AIML', year: 3, section: 'A', face_enrolled: true, dob: '2003-05-14' },
      { student_id: 'STU002', name: 'Ananya Sharma', roll_number: '21B91A0512', department: 'AIML', year: 3, section: 'A', face_enrolled: true, dob: '2003-08-22' },
      { student_id: 'STU003', name: 'Karthik Verma', roll_number: '21B91A0545', department: 'AIML', year: 3, section: 'B', face_enrolled: false, dob: '2003-01-10' },
      { student_id: 'STU004', name: 'Priya Reddy', roll_number: '21B91A0405', department: 'ECE', year: 3, section: 'A', face_enrolled: true, dob: '2003-11-04' },
      { student_id: 'STU005', name: 'Rahul Teja', roll_number: '21B91A0210', department: 'CSE', year: 2, section: 'C', face_enrolled: false, dob: '2004-03-19' },
    ];
  }, [fetchedStudents]);

  const { data: attendanceData, isLoading: attendanceLoading } = useAttendanceSummary(
    selectedReport === 'attendance' || selectedReport === 'naac'
      ? {
          department: filters.department || undefined,
          year: filters.year || undefined,
          section: filters.section || undefined,
        }
      : {}
  );

  // Calculate report data
  const reportData = useMemo(() => {
    const safeStudents = Array.isArray(students) ? students : [];
    const totalStudents = safeStudents.length;
    const enrolledCount = safeStudents.filter(s => s.face_enrolled).length;
    const notEnrolledCount = totalStudents - enrolledCount;
    const enrollmentRate = totalStudents > 0 ? ((enrolledCount / totalStudents) * 100).toFixed(1) : '0.0';

    // Branch breakdown
    const branchMap = new Map<string, number>();
    safeStudents.forEach(s => {
      const dept = s.department || 'Unknown';
      branchMap.set(dept, (branchMap.get(dept) || 0) + 1);
    });

    // Year breakdown
    const yearMap = new Map<number, number>();
    safeStudents.forEach(s => {
      const yr = s.year ?? 0;
      yearMap.set(yr, (yearMap.get(yr) || 0) + 1);
    });

    // Section breakdown
    const sectionMap = new Map<string, number>();
    safeStudents.forEach(s => {
      const sec = s.section || 'Unknown';
      sectionMap.set(sec, (sectionMap.get(sec) || 0) + 1);
    });

    return {
      totalStudents,
      enrolledCount,
      notEnrolledCount,
      enrollmentRate,
      branches: Array.from(branchMap.entries()).map(([name, count]) => ({ name, count, percent: totalStudents > 0 ? ((count / totalStudents) * 100).toFixed(1) : '0.0' })),
      years: Array.from(yearMap.entries()).map(([year, count]) => ({ year, count, percent: totalStudents > 0 ? ((count / totalStudents) * 100).toFixed(1) : '0.0' })),
      sections: Array.from(sectionMap.entries()).map(([name, count]) => ({ name, count, percent: totalStudents > 0 ? ((count / totalStudents) * 100).toFixed(1) : '0.0' })),
    };
  }, [students]);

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

  // Generate and download CSV
  const handleExportCSV = () => {
    let headers: string[] = [];
    let rows: string[][] = [];

    if (selectedReport === 'naac') {
      headers = ['Branch/Department', 'Total Enrolled Students', 'Biometric Verified Count', 'Biometric Enrolled %', 'Average Attendance %', 'Accreditation Passable % (>=75%)', 'Barred % (<65%)'];
      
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
          
          const hasBarred = row.subjects.some(s => s.eligibility === 'barred');
          const hasConditional = row.subjects.some(s => s.eligibility === 'conditional');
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
    } else if (selectedReport === 'attendance') {
      headers = ['Student ID', 'Name', 'Roll Number', 'Overall Attendance %', 'Eligibility'];
      rows = (attendanceData ?? []).map(row => {
        // Find worst eligibility to show overall
        const hasBarred = row.subjects.some(s => s.eligibility === 'barred');
        const hasConditional = row.subjects.some(s => s.eligibility === 'conditional');
        const overallEligibility = hasBarred ? 'Barred' : hasConditional ? 'Conditional' : 'Eligible';
        
        return [
          row.student_id,
          row.student_name,
          row.roll_number || '',
          (row.overall_percentage ?? 0).toFixed(2),
          overallEligibility
        ];
      });
    } else {
      headers = ['Student ID', 'Name', 'Roll Number', 'Branch', 'Year', 'Section', 'DOB', 'Face Enrolled'];
      rows = students.map(s => [
        s.student_id || '',
        s.name,
        s.roll_number || '',
        s.department,
        String(s.year),
        s.section,
        s.dob ? format(new Date(s.dob), 'yyyy-MM-dd') : '',
        s.face_enrolled ? 'Yes' : 'No',
      ]);
    }

    const csvContent = [
      headers.join(','),
      ...rows.map(row => row.map(cell => `"${cell}"`).join(','))
    ].join('\n');

    const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
    const link = document.createElement('a');
    const url = URL.createObjectURL(blob);
    link.setAttribute('href', url);
    link.setAttribute('download', `student-report-${selectedReport || 'enrollment'}-${format(new Date(), 'yyyy-MM-dd')}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  // Print report
  const handlePrint = () => {
    window.print();
  };

  const selectedReportConfig = REPORT_TYPES.find(r => r.id === selectedReport);

  return (
    <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs">
      <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} className="space-y-8">
          <PageHeader
            title="Student Reports Dashboard"
            subtitle="Generate and export comprehensive student reports"
            actions={
              <div className="flex gap-2">
                <button 
                  onClick={handleExportCSV}
                  disabled={!selectedReport}
                  className={`px-4 py-2 text-sm rounded-lg flex items-center gap-2 transition-all ${
                    selectedReport 
                      ? 'bg-green-500 text-white hover:bg-green-600' 
                      : 'bg-slate-200 text-slate-400 cursor-not-allowed'
                  }`}
                >
                  <FileSpreadsheet className="w-4 h-4" />
                  Export CSV
                </button>
                <button 
                  onClick={handlePrint}
                  disabled={!selectedReport}
                  className={`px-4 py-2 text-sm rounded-lg flex items-center gap-2 transition-all ${
                    selectedReport 
                      ? 'bg-blue-500 text-white hover:bg-blue-600' 
                      : 'bg-slate-200 text-slate-400 cursor-not-allowed'
                  }`}
                >
                  <Printer className="w-4 h-4" />
                  Print Report
                </button>
              </div>
            }
          />

          {/* Filters */}
          <FilterBar onReset={() => setFilters({ department: '', year: 0, section: '', search: '', page: 1, per_page: 1000 })}>
            <select 
              className="px-3 py-2 bg-white border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
              value={filters.department}
              onChange={(e) => setFilters({ ...filters, department: e.target.value })}
            >
              <option value="">All Branches</option>
              {branches.map(b => <option key={b} value={b}>{b}</option>)}
            </select>
            <select 
              className="px-3 py-2 bg-white border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
              value={filters.year}
              onChange={(e) => setFilters({ ...filters, year: parseInt(e.target.value) })}
            >
              <option value="0">All Years</option>
              {years.map(y => <option key={y} value={y}>Year {y}</option>)}
            </select>
            <select 
              className="px-3 py-2 bg-white border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
              value={filters.section}
              onChange={(e) => setFilters({ ...filters, section: e.target.value })}
            >
              <option value="">All Sections</option>
              {sections.map(s => <option key={s} value={s}>Section {s}</option>)}
            </select>
          </FilterBar>

          {/* Quick Stats */}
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
              title="Pending"
              value={reportData.notEnrolledCount}
              icon={<AlertTriangle className="w-5 h-5" />}
              glow="red"
            />
            <MetricCard
              title="Enrollment Rate"
              value={reportData.enrollmentRate}
              unit="%"
              icon={<Award className="w-5 h-5" />}
              glow="violet"
            />
          </section>

          {/* Report Type Selection */}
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
                    transition={{ delay: index * 0.05 }}
                    onClick={() => setSelectedReport(report.id)}
                    className={`
                      relative p-6 rounded-xl border-2 cursor-pointer transition-all
                      ${isSelected 
                        ? `${reportColors.border} ${reportColors.light}` 
                        : 'border-slate-200 dark:border-slate-800 hover:border-slate-300 dark:hover:border-slate-700 bg-slate-50/50 dark:bg-slate-900/60'
                      }
                    `}
                  >
                    <div className="flex items-start gap-4">
                      <div className={`p-3 rounded-xl ${reportColors.light} ${reportColors.text}`}>
                        {report.icon}
                      </div>
                      <div className="flex-1">
                        <h3 className="font-bold text-slate-900 dark:text-white mb-1 font-sora">{report.title}</h3>
                        <p className="text-sm text-slate-600 dark:text-slate-400 font-mono">{report.description}</p>
                      </div>
                      {isSelected && (
                        <div className={`absolute top-4 right-4 w-6 h-6 ${reportColors.bg} rounded-full flex items-center justify-center`}>
                          <svg className="w-4 h-4 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                          </svg>
                        </div>
                      )}
                    </div>
                    <div className="mt-4 flex items-center justify-between">
                      <button 
                        onClick={(e) => {
                          e.stopPropagation();
                          setSelectedReport(report.id);
                          setShowPreview(true);
                        }}
                        className="text-sm text-blue-600 hover:text-blue-700 flex items-center gap-1"
                      >
                        <Eye className="w-4 h-4" />
                        Preview
                      </button>
                      <button 
                        onClick={(e) => {
                          e.stopPropagation();
                          setSelectedReport(report.id);
                        }}
                        className={`text-sm ${reportColors.text} flex items-center gap-1`}
                      >
                        Select
                        <ChevronRight className="w-4 h-4" />
                      </button>
                    </div>
                  </motion.div>
                );
              })}
            </div>
          </section>

          {/* Report Preview */}
          <AnimatePresence>
            {showPreview && selectedReport && (
              <motion.div
                initial={{ opacity: 0, height: 0 }}
                animate={{ opacity: 1, height: 'auto' }}
                exit={{ opacity: 0, height: 0 }}
              >
                <GlassCard className="overflow-hidden">
                  <div className="flex items-center justify-between mb-6 pb-4 border-b border-slate-200 dark:border-slate-800">
                    <div>
                      <h3 className="text-xl font-bold text-slate-900 dark:text-white font-sora">
                        {selectedReportConfig?.title} Preview
                      </h3>
                      <p className="text-sm text-slate-600 dark:text-slate-400 font-mono">
                        Generated on {format(new Date(), 'MMMM dd, yyyy')}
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
                        Print
                      </button>
                      <button 
                        onClick={() => setShowPreview(false)}
                        className="px-4 py-2 bg-slate-200 dark:bg-slate-800 text-slate-800 dark:text-slate-200 rounded-xl hover:bg-slate-300 dark:hover:bg-slate-700 cursor-pointer transition-all"
                      >
                        Close
                      </button>
                    </div>
                  </div>

                  {/* Report Content Based on Type */}
                  <div className="space-y-6">
                    {/* Enrollment Report */}
                    {selectedReport === 'enrollment' && (
                      <>
                        <div className="grid grid-cols-3 gap-4">
                          <div className="bg-blue-50 rounded-lg p-4 text-center">
                            <p className="text-3xl font-bold text-blue-600">{reportData.totalStudents}</p>
                            <p className="text-sm text-slate-600">Total Students</p>
                          </div>
                          <div className="bg-green-50 rounded-lg p-4 text-center">
                            <p className="text-3xl font-bold text-green-600">{reportData.enrolledCount}</p>
                            <p className="text-sm text-slate-600">Enrolled</p>
                          </div>
                          <div className="bg-red-50 rounded-lg p-4 text-center">
                            <p className="text-3xl font-bold text-red-600">{reportData.notEnrolledCount}</p>
                            <p className="text-sm text-slate-600">Not Enrolled</p>
                          </div>
                        </div>
                        <div className="overflow-x-auto">
                          <table className="w-full text-sm">
                            <thead className="bg-slate-100">
                              <tr>
                                <th className="px-4 py-2 text-left">Student ID</th>
                                <th className="px-4 py-2 text-left">Name</th>
                                <th className="px-4 py-2 text-left">Roll No</th>
                                <th className="px-4 py-2 text-left">Branch</th>
                                <th className="px-4 py-2 text-center">Year</th>
                                <th className="px-4 py-2 text-center">Section</th>
                                <th className="px-4 py-2 text-center">Enrolled</th>
                              </tr>
                            </thead>
                            <tbody>
                              {students.slice(0, 10).map((s, i) => (
                                <tr key={s.student_id} className={i % 2 === 0 ? 'bg-white' : 'bg-slate-50'}>
                                  <td className="px-4 py-2">{s.student_id}</td>
                                  <td className="px-4 py-2">{s.name}</td>
                                  <td className="px-4 py-2">{s.roll_number}</td>
                                  <td className="px-4 py-2">{s.department}</td>
                                  <td className="px-4 py-2 text-center">{s.year}</td>
                                  <td className="px-4 py-2 text-center">{s.section}</td>
                                  <td className="px-4 py-2 text-center">
                                    <span className={`px-2 py-1 rounded text-xs ${s.face_enrolled ? 'bg-green-100 text-green-700' : 'bg-red-100 text-red-700'}`}>
                                      {s.face_enrolled ? 'Yes' : 'No'}
                                    </span>
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                        {students.length > 10 && (
                          <p className="text-center text-sm text-slate-500">
                            Showing 10 of {students.length} students. Export CSV for complete data.
                          </p>
                        )}
                      </>
                    )}

                    {/* Branch-wise Report */}
                    {selectedReport === 'branch' && (
                      <div className="overflow-x-auto">
                        <table className="w-full text-sm">
                          <thead className="bg-slate-100">
                            <tr>
                              <th className="px-4 py-2 text-left">Branch</th>
                              <th className="px-4 py-2 text-right">Count</th>
                              <th className="px-4 py-2 text-right">Percentage</th>
                              <th className="px-4 py-2 text-left">Progress</th>
                            </tr>
                          </thead>
                          <tbody>
                            {reportData.branches.map((b, i) => (
                              <tr key={b.name} className={i % 2 === 0 ? 'bg-white' : 'bg-slate-50'}>
                                <td className="px-4 py-2 font-medium">{b.name}</td>
                                <td className="px-4 py-2 text-right">{b.count}</td>
                                <td className="px-4 py-2 text-right">{b.percent}%</td>
                                <td className="px-4 py-2">
                                  <div className="w-full bg-slate-200 rounded-full h-2">
                                    <div 
                                      className="bg-blue-500 h-2 rounded-full" 
                                      style={{ width: `${b.percent}%` }}
                                    />
                                  </div>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}

                    {/* Year-wise Report */}
                    {selectedReport === 'year' && (
                      <div className="overflow-x-auto">
                        <table className="w-full text-sm">
                          <thead className="bg-slate-100">
                            <tr>
                              <th className="px-4 py-2 text-left">Year</th>
                              <th className="px-4 py-2 text-right">Count</th>
                              <th className="px-4 py-2 text-right">Percentage</th>
                              <th className="px-4 py-2 text-left">Progress</th>
                            </tr>
                          </thead>
                          <tbody>
                            {reportData.years.map((y, i) => (
                              <tr key={y.year} className={i % 2 === 0 ? 'bg-white' : 'bg-slate-50'}>
                                <td className="px-4 py-2 font-medium">Year {y.year}</td>
                                <td className="px-4 py-2 text-right">{y.count}</td>
                                <td className="px-4 py-2 text-right">{y.percent}%</td>
                                <td className="px-4 py-2">
                                  <div className="w-full bg-slate-200 rounded-full h-2">
                                    <div 
                                      className="bg-violet-500 h-2 rounded-full" 
                                      style={{ width: `${y.percent}%` }}
                                    />
                                  </div>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}

                    {/* Section-wise Report */}
                    {selectedReport === 'section' && (
                      <div className="overflow-x-auto">
                        <table className="w-full text-sm">
                          <thead className="bg-slate-100">
                            <tr>
                              <th className="px-4 py-2 text-left">Section</th>
                              <th className="px-4 py-2 text-right">Count</th>
                              <th className="px-4 py-2 text-right">Percentage</th>
                              <th className="px-4 py-2 text-left">Progress</th>
                            </tr>
                          </thead>
                          <tbody>
                            {reportData.sections.map((s, i) => (
                              <tr key={s.name} className={i % 2 === 0 ? 'bg-white' : 'bg-slate-50'}>
                                <td className="px-4 py-2 font-medium">Section {s.name}</td>
                                <td className="px-4 py-2 text-right">{s.count}</td>
                                <td className="px-4 py-2 text-right">{s.percent}%</td>
                                <td className="px-4 py-2">
                                  <div className="w-full bg-slate-200 rounded-full h-2">
                                    <div 
                                      className="bg-orange-500 h-2 rounded-full" 
                                      style={{ width: `${s.percent}%` }}
                                    />
                                  </div>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}

                    {/* Summary Report */}
                    {selectedReport === 'summary' && (
                      <div className="space-y-6">
                        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                          <div className="bg-blue-50 rounded-lg p-4 text-center">
                            <p className="text-2xl font-bold text-blue-600">{reportData.totalStudents}</p>
                            <p className="text-xs text-slate-600">Total Students</p>
                          </div>
                          <div className="bg-green-50 rounded-lg p-4 text-center">
                            <p className="text-2xl font-bold text-green-600">{reportData.branches.length}</p>
                            <p className="text-xs text-slate-600">Branches</p>
                          </div>
                          <div className="bg-violet-50 rounded-lg p-4 text-center">
                            <p className="text-2xl font-bold text-violet-600">{reportData.years.length}</p>
                            <p className="text-xs text-slate-600">Years</p>
                          </div>
                          <div className="bg-orange-50 rounded-lg p-4 text-center">
                            <p className="text-2xl font-bold text-orange-600">{reportData.sections.length}</p>
                            <p className="text-xs text-slate-600">Sections</p>
                          </div>
                        </div>
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                          <div>
                            <h4 className="font-bold text-slate-900 dark:text-white mb-3 font-sora">Top Branches</h4>
                            {reportData.branches.slice(0, 5).map((b) => (
                              <div key={b.name} className="flex justify-between items-center py-2 border-b border-slate-200 dark:border-slate-800">
                                <span className="text-sm text-slate-700 dark:text-slate-300">{b.name}</span>
                                <span className="text-sm font-medium text-slate-900 dark:text-white">{b.count} ({b.percent}%)</span>
                              </div>
                            ))}
                          </div>
                          <div>
                            <h4 className="font-bold text-slate-900 dark:text-white mb-3 font-sora">Year Distribution</h4>
                            {reportData.years.map((y) => (
                              <div key={y.year} className="flex justify-between items-center py-2 border-b border-slate-200 dark:border-slate-800">
                                <span className="text-sm text-slate-700 dark:text-slate-300">Year {y.year}</span>
                                <span className="text-sm font-medium text-slate-900 dark:text-white">{y.count} ({y.percent}%)</span>
                              </div>
                            ))}
                          </div>
                        </div>
                      </div>
                    )}

                    {/* Attendance Report */}
                    {selectedReport === 'attendance' && (
                      <div className="space-y-6">
                        {attendanceLoading ? (
                          <div className="flex flex-col items-center justify-center py-12">
                            <Loader2 className="w-8 h-8 text-cyan-500 animate-spin mb-4" />
                            <p className="text-slate-600 dark:text-slate-400">Loading attendance data...</p>
                          </div>
                        ) : !attendanceData || attendanceData.length === 0 ? (
                          <div className="text-center py-12">
                            <AlertTriangle className="w-16 h-16 text-amber-500 mx-auto mb-4" />
                            <h3 className="text-xl font-bold text-slate-900 dark:text-white mb-2 font-sora">No Data Available</h3>
                            <p className="text-slate-600 dark:text-slate-400">No attendance records found for the current filters.</p>
                          </div>
                        ) : (
                          <>
                            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                              <div className="bg-blue-50 rounded-lg p-4 text-center">
                                <p className="text-3xl font-bold text-blue-600">{attendanceData.length}</p>
                                <p className="text-sm text-slate-600">Total Records</p>
                              </div>
                              <div className="bg-green-50 rounded-lg p-4 text-center">
                                <p className="text-3xl font-bold text-green-600">
                                  {attendanceData.filter(d => !d.subjects.some(s => s.eligibility === 'barred')).length}
                                </p>
                                <p className="text-sm text-slate-600">Eligible Students</p>
                              </div>
                              <div className="bg-red-50 rounded-lg p-4 text-center">
                                <p className="text-3xl font-bold text-red-600">
                                  {attendanceData.filter(d => d.subjects.some(s => s.eligibility === 'barred')).length}
                                </p>
                                <p className="text-sm text-slate-600">Barred Students</p>
                              </div>
                            </div>
                            <div className="overflow-x-auto">
                              <table className="w-full text-sm">
                                <thead className="bg-slate-100">
                                  <tr>
                                    <th className="px-4 py-2 text-left">Student ID</th>
                                    <th className="px-4 py-2 text-left">Name</th>
                                    <th className="px-4 py-2 text-left">Roll No</th>
                                    <th className="px-4 py-2 text-right">Overall %</th>
                                    <th className="px-4 py-2 text-center">Status</th>
                                  </tr>
                                </thead>
                                <tbody>
                                  {attendanceData.slice(0, 50).map((row, i) => {
                                    const hasBarred = row.subjects.some(s => s.eligibility === 'barred');
                                    const hasConditional = row.subjects.some(s => s.eligibility === 'conditional');
                                    return (
                                      <tr key={row.student_id} className={i % 2 === 0 ? 'bg-white' : 'bg-slate-50'}>
                                        <td className="px-4 py-2">{row.student_id}</td>
                                        <td className="px-4 py-2">{row.student_name}</td>
                                        <td className="px-4 py-2">{row.roll_number || '-'}</td>
                                        <td className="px-4 py-2 text-right font-medium">
                                          {(row.overall_percentage ?? 0).toFixed(1)}%
                                        </td>
                                        <td className="px-4 py-2 text-center">
                                          <span className={`px-2 py-1 rounded text-xs ${
                                            hasBarred ? 'bg-red-100 text-red-700' :
                                            hasConditional ? 'bg-orange-100 text-orange-700' :
                                            'bg-green-100 text-green-700'
                                          }`}>
                                            {hasBarred ? 'Barred' : hasConditional ? 'Conditional' : 'Eligible'}
                                          </span>
                                        </td>
                                      </tr>
                                    );
                                  })}
                                </tbody>
                              </table>
                            </div>
                            {attendanceData.length > 50 && (
                              <p className="text-center text-sm text-slate-500">
                                Showing 50 of {attendanceData.length} records. Export CSV for complete data.
                              </p>
                            )}
                          </>
                        )}
                      </div>
                    )}

                    {/* NAAC/NBA Accreditation Report */}
                    {selectedReport === 'naac' && (
                      <div className="space-y-6">
                        <div className="flex items-center gap-3 p-4 rounded-xl border border-emerald-500/20 bg-emerald-500/5">
                          <Award className="w-5 h-5 text-emerald-600 shrink-0" />
                          <div>
                            <p className="font-semibold text-emerald-800 text-sm">
                              NAAC/NBA Accreditation Alignment Ledger (P2-12)
                            </p>
                            <p className="text-xs text-slate-600 mt-0.5">
                              Continuous evaluation statistics matching criteria 2.2.1 (Student Centered Methods) and 2.6.3 (Pass percentage of students).
                            </p>
                          </div>
                        </div>
                        {attendanceLoading ? (
                          <div className="flex flex-col items-center justify-center py-12">
                            <Loader2 className="w-8 h-8 text-emerald-500 animate-spin mb-4" />
                            <p className="text-slate-600">Calculating accreditation audit compliance metrics...</p>
                          </div>
                        ) : (
                          <div className="overflow-x-auto">
                            <table className="w-full text-sm text-left">
                              <thead className="bg-slate-100">
                                <tr>
                                  <th className="px-4 py-2">Branch/Dept</th>
                                  <th className="px-4 py-2 text-center">Strength</th>
                                  <th className="px-4 py-2 text-center">Biometric Verification Rate</th>
                                  <th className="px-4 py-2 text-center">Avg Attendance</th>
                                  <th className="px-4 py-2 text-center">Accreditation Passable % (&gt;=75%)</th>
                                  <th className="px-4 py-2 text-center">Barred % (&lt;65%)</th>
                                </tr>
                              </thead>
                              <tbody>
                                {(() => {
                                  const branchMap: Record<string, { total: number; enrolled: number }> = {};
                                  students.forEach(s => {
                                    if (!branchMap[s.department]) branchMap[s.department] = { total: 0, enrolled: 0 };
                                    branchMap[s.department].total += 1;
                                    if (s.face_enrolled) branchMap[s.department].enrolled += 1;
                                  });

                                  return Object.entries(branchMap).map(([branch, info]) => {
                                    const matchingAttendance = (attendanceData ?? []).filter(row => {
                                      const stud = students.find(s => s.student_id === row.student_id);
                                      return stud && stud.department === branch;
                                    });
                                    
                                    const count = matchingAttendance.length;
                                    const sum = matchingAttendance.reduce((s, r) => s + r.overall_percentage, 0);
                                    const barred = matchingAttendance.filter(r => r.subjects.some(s => s.eligibility === 'barred')).length;
                                    const eligible = matchingAttendance.filter(r => !r.subjects.some(s => s.eligibility === 'barred' || s.eligibility === 'conditional')).length;
                                    
                                    const bioPct = info.total > 0 ? ((info.enrolled / info.total) * 100).toFixed(1) : '0.0';
                                    const avgAtt = count > 0 ? (sum / count).toFixed(1) : '0.0';
                                    const eligiblePct = count > 0 ? ((eligible / count) * 100).toFixed(1) : '0.0';
                                    const barredPct = count > 0 ? ((barred / count) * 100).toFixed(1) : '0.0';
                                    
                                    return (
                                      <tr key={branch} className="hover:bg-slate-100 dark:hover:bg-slate-800/40 border-b border-slate-200 dark:border-slate-800 transition-colors">
                                        <td className="px-4 py-3 font-semibold text-slate-900 dark:text-white">{branch}</td>
                                        <td className="px-4 py-3 text-center text-slate-700 dark:text-slate-300">{info.total}</td>
                                        <td className="px-4 py-3 text-center font-medium font-mono text-slate-700 dark:text-slate-300">{bioPct}%</td>
                                        <td className="px-4 py-3 text-center font-medium font-mono text-slate-700 dark:text-slate-300">{avgAtt}%</td>
                                        <td className="px-4 py-3 text-center text-emerald-600 dark:text-emerald-400 font-semibold font-mono">{eligiblePct}%</td>
                                        <td className="px-4 py-3 text-center text-rose-600 dark:text-rose-400 font-semibold font-mono">{barredPct}%</td>
                                      </tr>
                                    );
                                  });
                                })()}
                              </tbody>
                            </table>
                          </div>
                        )}
                      </div>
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
              className="fixed bottom-6 left-1/2 -translate-x-1/2 bg-black text-white px-6 py-3 rounded-xl shadow-2xl flex items-center gap-4"
            >
              <span className="text-sm">
                <span className="font-bold">{selectedReportConfig?.title}</span> selected
              </span>
              <div className="flex gap-2">
                <button 
                  onClick={() => setShowPreview(true)}
                  className="px-4 py-2 bg-blue-500 rounded-lg hover:bg-blue-600 flex items-center gap-2"
                >
                  <Eye className="w-4 h-4" />
                  Preview
                </button>
                <button 
                  onClick={handleExportCSV}
                  className="px-4 py-2 bg-green-500 rounded-lg hover:bg-green-600 flex items-center gap-2"
                >
                  <Download className="w-4 h-4" />
                  Export CSV
                </button>
                <button 
                  onClick={handlePrint}
                  className="px-4 py-2 bg-slate-600 rounded-lg hover:bg-slate-500 flex items-center gap-2"
                >
                  <Printer className="w-4 h-4" />
                  Print
                </button>
              </div>
            </motion.div>
          )}
        </motion.div>

      {/* Print Styles */}
      <style>{`
        @media print {
          body * { visibility: hidden; }
          .glass, .glass * { visibility: visible; }
          .glass { position: absolute; left: 0; top: 0; width: 100%; }
          button, .fixed { display: none !important; }
        }
      `}</style>
    </div>
  );
}