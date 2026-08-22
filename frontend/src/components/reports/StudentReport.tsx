import { useMemo } from 'react';
import { format } from 'date-fns';
import type { Student } from '@/types/api';

interface StudentReportProps {
  students: Student[];
  filters: {
    department?: string;
    year?: number;
    section?: string;
  };
}

export const StudentReport = ({ students, filters }: StudentReportProps) => {
  const reportData = useMemo(() => {
    // Calculate statistics
    const totalStudents = students.length;
    const enrolledCount = students.filter(s => s.face_enrolled).length;
    const notEnrolledCount = totalStudents - enrolledCount;
    const enrollmentRate = totalStudents > 0 ? ((enrolledCount / totalStudents) * 100).toFixed(2) : '0.00';

    // Branch breakdown
    const branchMap = new Map<string, number>();
    students.forEach(s => {
      const count = branchMap.get(s.department) || 0;
      branchMap.set(s.department, count + 1);
    });

    // Year breakdown
    const yearMap = new Map<number, number>();
    students.forEach(s => {
      const count = yearMap.get(s.year) || 0;
      yearMap.set(s.year, count + 1);
    });

    // Section breakdown
    const sectionMap = new Map<string, number>();
    students.forEach(s => {
      const count = sectionMap.get(s.section) || 0;
      sectionMap.set(s.section, count + 1);
    });

    return {
      totalStudents,
      enrolledCount,
      notEnrolledCount,
      enrollmentRate,
      branches: Array.from(branchMap.entries()).map(([name, count]) => ({ name, count })),
      years: Array.from(yearMap.entries()).map(([year, count]) => ({ year, count })),
      sections: Array.from(sectionMap.entries()).map(([name, count]) => ({ name, count })),
    };
  }, [students]);

  const handlePrint = () => {
    window.print();
  };

  const handleExportCSV = () => {
    const headers = ['Student ID', 'Name', 'Roll Number', 'Branch', 'Year', 'Section', 'DOB', 'Face Enrolled'];
    const rows = students.map(s => [
      s.student_id,
      s.name,
      s.roll_number,
      s.department,
      s.year,
      s.section,
      s.dob ? format(new Date(s.dob), 'yyyy-MM-dd') : '',
      s.face_enrolled ? 'Yes' : 'No',
    ]);

    const csvContent = [
      headers.join(','),
      ...rows.map(row => row.join(','))
    ].join('\n');

    const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
    const link = document.createElement('a');
    const url = URL.createObjectURL(blob);
    link.setAttribute('href', url);
    link.setAttribute('download', `student-report-${format(new Date(), 'yyyy-MM-dd')}.csv`);
    link.style.visibility = 'hidden';
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  return (
    <div className="bg-white dark:bg-slate-900/80 backdrop-blur-xl rounded-xl border border-slate-200 dark:border-slate-800 p-8 shadow-xl">
      {/* Header */}
      <div className="mb-8 pb-6 border-b border-slate-200 dark:border-slate-800">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-xl sm:text-2xl font-bold text-slate-900 dark:text-white mb-1 font-sora">Student Enrollment Report</h1>
            <p className="text-slate-600 dark:text-slate-400 font-mono text-xs">Generated on {format(new Date(), 'MMMM dd, yyyy')}</p>
          </div>
          <div className="flex gap-3 font-sora font-medium text-xs">
            <button
              onClick={handlePrint}
              className="px-4 py-2 bg-cyan-600 hover:bg-cyan-500 text-white rounded-xl cursor-pointer transition-all shadow-md"
            >
              Print Report
            </button>
            <button
              onClick={handleExportCSV}
              className="px-4 py-2 bg-emerald-600 hover:bg-emerald-500 text-white rounded-xl cursor-pointer transition-all shadow-md"
            >
              Export CSV
            </button>
          </div>
        </div>
      </div>

      {/* Filters Applied */}
      {(filters.department || filters.year || filters.section) && (
        <div className="mb-6 p-4 bg-cyan-500/10 border border-cyan-500/30 rounded-xl">
          <h3 className="font-semibold text-slate-900 dark:text-white mb-2 font-sora">Filters Applied:</h3>
          <div className="flex flex-wrap gap-2 font-mono text-xs">
            {filters.department && (
              <span className="px-3 py-1 bg-cyan-500/20 text-cyan-700 dark:text-cyan-300 rounded-full">
                Branch: {filters.department}
              </span>
            )}
            {filters.year && (
              <span className="px-3 py-1 bg-cyan-500/20 text-cyan-700 dark:text-cyan-300 rounded-full">
                Year: {filters.year}
              </span>
            )}
            {filters.section && (
              <span className="px-3 py-1 bg-cyan-500/20 text-cyan-700 dark:text-cyan-300 rounded-full">
                Section: {filters.section}
              </span>
            )}
          </div>
        </div>
      )}

      {/* Summary Statistics */}
      <div className="mb-8">
        <h2 className="text-base font-bold text-slate-900 dark:text-white mb-3 font-sora">Summary Statistics</h2>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <div className="bg-slate-100 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-800 rounded-xl p-4">
            <p className="text-xs text-slate-600 dark:text-slate-400 mb-1 font-mono">Total Students</p>
            <p className="text-xl sm:text-2xl font-bold text-slate-900 dark:text-white font-sora">{reportData.totalStudents}</p>
          </div>
          <div className="bg-emerald-500/10 border border-emerald-500/30 rounded-xl p-4">
            <p className="text-xs text-slate-600 dark:text-slate-400 mb-1 font-mono">Face Enrolled</p>
            <p className="text-xl sm:text-2xl font-bold text-emerald-600 dark:text-emerald-400 font-sora">{reportData.enrolledCount}</p>
          </div>
          <div className="bg-rose-500/10 border border-rose-500/30 rounded-xl p-4">
            <p className="text-xs text-slate-600 dark:text-slate-400 mb-1 font-mono">Not Enrolled</p>
            <p className="text-xl sm:text-2xl font-bold text-rose-600 dark:text-rose-400 font-sora">{reportData.notEnrolledCount}</p>
          </div>
          <div className="bg-cyan-500/10 border border-cyan-500/30 rounded-xl p-4">
            <p className="text-xs text-slate-600 dark:text-slate-400 mb-1 font-mono">Enrollment Rate</p>
            <p className="text-xl sm:text-2xl font-bold text-cyan-600 dark:text-cyan-400 font-sora">{reportData.enrollmentRate}%</p>
          </div>
        </div>
      </div>

      {/* Branch Distribution */}
      <div className="mb-8">
        <h2 className="text-xl font-bold text-slate-900 dark:text-white mb-4 font-sora">Branch Distribution</h2>
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead>
              <tr className="bg-slate-100 dark:bg-slate-800 text-slate-900 dark:text-white font-sora">
                <th className="px-4 py-3 text-left text-sm font-semibold">Branch</th>
                <th className="px-4 py-3 text-right text-sm font-semibold">Student Count</th>
                <th className="px-4 py-3 text-right text-sm font-semibold">Percentage</th>
              </tr>
            </thead>
            <tbody>
              {reportData.branches.map((branch, index) => (
                <tr key={branch.name} className={`border-b border-slate-200 dark:border-slate-800 ${index % 2 === 0 ? 'bg-white dark:bg-slate-900/60' : 'bg-slate-50 dark:bg-slate-900/30'}`}>
                  <td className="px-4 py-3 text-sm text-slate-900 dark:text-slate-200">{branch.name}</td>
                  <td className="px-4 py-3 text-sm text-slate-900 dark:text-slate-200 text-right font-mono">{branch.count}</td>
                  <td className="px-4 py-3 text-sm text-slate-900 dark:text-slate-200 text-right font-mono">
                    {((branch.count / reportData.totalStudents) * 100).toFixed(1)}%
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Year Distribution */}
      <div className="mb-8">
        <h2 className="text-xl font-bold text-slate-900 dark:text-white mb-4 font-sora">Year Distribution</h2>
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead>
              <tr className="bg-slate-100 dark:bg-slate-800 text-slate-900 dark:text-white font-sora">
                <th className="px-4 py-3 text-left text-sm font-semibold">Year</th>
                <th className="px-4 py-3 text-right text-sm font-semibold">Student Count</th>
                <th className="px-4 py-3 text-right text-sm font-semibold">Percentage</th>
              </tr>
            </thead>
            <tbody>
              {reportData.years.map((year, index) => (
                <tr key={year.year} className={`border-b border-slate-200 dark:border-slate-800 ${index % 2 === 0 ? 'bg-white dark:bg-slate-900/60' : 'bg-slate-50 dark:bg-slate-900/30'}`}>
                  <td className="px-4 py-3 text-sm text-slate-900 dark:text-slate-200">Year {year.year}</td>
                  <td className="px-4 py-3 text-sm text-slate-900 dark:text-slate-200 text-right font-mono">{year.count}</td>
                  <td className="px-4 py-3 text-sm text-slate-900 dark:text-slate-200 text-right font-mono">
                    {((year.count / reportData.totalStudents) * 100).toFixed(1)}%
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Section Distribution */}
      <div className="mb-8">
        <h2 className="text-xl font-bold text-slate-900 dark:text-white mb-4 font-sora">Section Distribution</h2>
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead>
              <tr className="bg-slate-100 dark:bg-slate-800 text-slate-900 dark:text-white font-sora">
                <th className="px-4 py-3 text-left text-sm font-semibold">Section</th>
                <th className="px-4 py-3 text-right text-sm font-semibold">Student Count</th>
                <th className="px-4 py-3 text-right text-sm font-semibold">Percentage</th>
              </tr>
            </thead>
            <tbody>
              {reportData.sections.map((section, index) => (
                <tr key={section.name} className={`border-b border-slate-200 dark:border-slate-800 ${index % 2 === 0 ? 'bg-white dark:bg-slate-900/60' : 'bg-slate-50 dark:bg-slate-900/30'}`}>
                  <td className="px-4 py-3 text-sm text-slate-900 dark:text-slate-200">Section {section.name}</td>
                  <td className="px-4 py-3 text-sm text-slate-900 dark:text-slate-200 text-right font-mono">{section.count}</td>
                  <td className="px-4 py-3 text-sm text-slate-900 dark:text-slate-200 text-right font-mono">
                    {((section.count / reportData.totalStudents) * 100).toFixed(1)}%
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Student List */}
      <div className="mb-8">
        <h2 className="text-xl font-bold text-slate-900 dark:text-white mb-4 font-sora">Student List</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-sm font-mono">
            <thead>
              <tr className="bg-slate-100 dark:bg-slate-800 text-slate-900 dark:text-white font-sora">
                <th className="px-3 py-2 text-left font-semibold">Student ID</th>
                <th className="px-3 py-2 text-left font-semibold">Name</th>
                <th className="px-3 py-2 text-left font-semibold">Roll No</th>
                <th className="px-3 py-2 text-left font-semibold">Branch</th>
                <th className="px-3 py-2 text-center font-semibold">Year</th>
                <th className="px-3 py-2 text-center font-semibold">Section</th>
                <th className="px-3 py-2 text-center font-semibold">Enrolled</th>
              </tr>
            </thead>
            <tbody>
              {students.slice(0, 50).map((student, index) => (
                <tr key={student.student_id} className={`border-b border-slate-200 dark:border-slate-800 ${index % 2 === 0 ? 'bg-white dark:bg-slate-900/60' : 'bg-slate-50 dark:bg-slate-900/30'}`}>
                  <td className="px-3 py-2 text-slate-900 dark:text-slate-200">{student.student_id}</td>
                  <td className="px-3 py-2 text-slate-900 dark:text-slate-200 font-sora">{student.name}</td>
                  <td className="px-3 py-2 text-slate-900 dark:text-slate-200">{student.roll_number}</td>
                  <td className="px-3 py-2 text-slate-900 dark:text-slate-200">{student.department}</td>
                  <td className="px-3 py-2 text-center text-slate-900 dark:text-slate-200">{student.year}</td>
                  <td className="px-3 py-2 text-center text-slate-900 dark:text-slate-200">{student.section}</td>
                  <td className="px-3 py-2 text-center">
                    {student.face_enrolled ? (
                      <span className="px-2 py-1 bg-emerald-500/20 text-emerald-600 dark:text-emerald-400 rounded text-xs font-semibold">Yes</span>
                    ) : (
                      <span className="px-2 py-1 bg-rose-500/20 text-rose-600 dark:text-rose-400 rounded text-xs font-semibold">No</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {students.length > 50 && (
            <p className="text-sm text-slate-600 dark:text-slate-400 mt-4 text-center font-mono">
              Showing first 50 of {students.length} students. Export CSV for complete list.
            </p>
          )}
        </div>
      </div>

      {/* Footer */}
      <div className="pt-6 border-t border-slate-200 text-center text-sm text-slate-600">
        <p>VIGNAN SMARTCLASS - Student Enrollment Report</p>
        <p className="mt-1">VFSTR — Guntur, AP</p>
      </div>

      {/* Print Styles */}
      <style>{`
        @media print {
          body * {
            visibility: hidden;
          }
          .bg-white.rounded-xl, .bg-white.rounded-xl * {
            visibility: visible;
          }
          .bg-white.rounded-xl {
            position: absolute;
            left: 0;
            top: 0;
            width: 100%;
          }
          button {
            display: none !important;
          }
        }
      `}</style>
    </div>
  );
};
