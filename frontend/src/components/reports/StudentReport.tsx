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
    <div className="bg-white rounded-xl border border-slate-200 p-8">
      {/* Header */}
      <div className="mb-8 pb-6 border-b border-slate-200">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-3xl font-bold text-black mb-2">Student Enrollment Report</h1>
            <p className="text-slate-600">Generated on {format(new Date(), 'MMMM dd, yyyy')}</p>
          </div>
          <div className="flex gap-3">
            <button
              onClick={handlePrint}
              className="px-4 py-2 bg-blue-500 text-white rounded-lg hover:bg-blue-600 transition-colors"
            >
              Print Report
            </button>
            <button
              onClick={handleExportCSV}
              className="px-4 py-2 bg-green-500 text-white rounded-lg hover:bg-green-600 transition-colors"
            >
              Export CSV
            </button>
          </div>
        </div>
      </div>

      {/* Filters Applied */}
      {(filters.department || filters.year || filters.section) && (
        <div className="mb-6 p-4 bg-blue-50 border border-blue-200 rounded-lg">
          <h3 className="font-semibold text-black mb-2">Filters Applied:</h3>
          <div className="flex flex-wrap gap-2">
            {filters.department && (
              <span className="px-3 py-1 bg-blue-100 text-blue-700 rounded-full text-sm">
                Branch: {filters.department}
              </span>
            )}
            {filters.year && (
              <span className="px-3 py-1 bg-blue-100 text-blue-700 rounded-full text-sm">
                Year: {filters.year}
              </span>
            )}
            {filters.section && (
              <span className="px-3 py-1 bg-blue-100 text-blue-700 rounded-full text-sm">
                Section: {filters.section}
              </span>
            )}
          </div>
        </div>
      )}

      {/* Summary Statistics */}
      <div className="mb-8">
        <h2 className="text-xl font-bold text-black mb-4">Summary Statistics</h2>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <div className="bg-slate-50 rounded-lg p-4">
            <p className="text-sm text-slate-600 mb-1">Total Students</p>
            <p className="text-3xl font-bold text-black">{reportData.totalStudents}</p>
          </div>
          <div className="bg-green-50 rounded-lg p-4">
            <p className="text-sm text-slate-600 mb-1">Face Enrolled</p>
            <p className="text-3xl font-bold text-green-600">{reportData.enrolledCount}</p>
          </div>
          <div className="bg-red-50 rounded-lg p-4">
            <p className="text-sm text-slate-600 mb-1">Not Enrolled</p>
            <p className="text-3xl font-bold text-red-600">{reportData.notEnrolledCount}</p>
          </div>
          <div className="bg-blue-50 rounded-lg p-4">
            <p className="text-sm text-slate-600 mb-1">Enrollment Rate</p>
            <p className="text-3xl font-bold text-blue-600">{reportData.enrollmentRate}%</p>
          </div>
        </div>
      </div>

      {/* Branch Distribution */}
      <div className="mb-8">
        <h2 className="text-xl font-bold text-black mb-4">Branch Distribution</h2>
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead>
              <tr className="bg-slate-100">
                <th className="px-4 py-3 text-left text-sm font-semibold text-black">Branch</th>
                <th className="px-4 py-3 text-right text-sm font-semibold text-black">Student Count</th>
                <th className="px-4 py-3 text-right text-sm font-semibold text-black">Percentage</th>
              </tr>
            </thead>
            <tbody>
              {reportData.branches.map((branch, index) => (
                <tr key={branch.name} className={index % 2 === 0 ? 'bg-white' : 'bg-slate-50'}>
                  <td className="px-4 py-3 text-sm text-black">{branch.name}</td>
                  <td className="px-4 py-3 text-sm text-black text-right">{branch.count}</td>
                  <td className="px-4 py-3 text-sm text-black text-right">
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
        <h2 className="text-xl font-bold text-black mb-4">Year Distribution</h2>
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead>
              <tr className="bg-slate-100">
                <th className="px-4 py-3 text-left text-sm font-semibold text-black">Year</th>
                <th className="px-4 py-3 text-right text-sm font-semibold text-black">Student Count</th>
                <th className="px-4 py-3 text-right text-sm font-semibold text-black">Percentage</th>
              </tr>
            </thead>
            <tbody>
              {reportData.years.map((year, index) => (
                <tr key={year.year} className={index % 2 === 0 ? 'bg-white' : 'bg-slate-50'}>
                  <td className="px-4 py-3 text-sm text-black">Year {year.year}</td>
                  <td className="px-4 py-3 text-sm text-black text-right">{year.count}</td>
                  <td className="px-4 py-3 text-sm text-black text-right">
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
        <h2 className="text-xl font-bold text-black mb-4">Section Distribution</h2>
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead>
              <tr className="bg-slate-100">
                <th className="px-4 py-3 text-left text-sm font-semibold text-black">Section</th>
                <th className="px-4 py-3 text-right text-sm font-semibold text-black">Student Count</th>
                <th className="px-4 py-3 text-right text-sm font-semibold text-black">Percentage</th>
              </tr>
            </thead>
            <tbody>
              {reportData.sections.map((section, index) => (
                <tr key={section.name} className={index % 2 === 0 ? 'bg-white' : 'bg-slate-50'}>
                  <td className="px-4 py-3 text-sm text-black">Section {section.name}</td>
                  <td className="px-4 py-3 text-sm text-black text-right">{section.count}</td>
                  <td className="px-4 py-3 text-sm text-black text-right">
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
        <h2 className="text-xl font-bold text-black mb-4">Student List</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="bg-slate-100">
                <th className="px-3 py-2 text-left font-semibold text-black">Student ID</th>
                <th className="px-3 py-2 text-left font-semibold text-black">Name</th>
                <th className="px-3 py-2 text-left font-semibold text-black">Roll No</th>
                <th className="px-3 py-2 text-left font-semibold text-black">Branch</th>
                <th className="px-3 py-2 text-center font-semibold text-black">Year</th>
                <th className="px-3 py-2 text-center font-semibold text-black">Section</th>
                <th className="px-3 py-2 text-center font-semibold text-black">Enrolled</th>
              </tr>
            </thead>
            <tbody>
              {students.slice(0, 50).map((student, index) => (
                <tr key={student.student_id} className={index % 2 === 0 ? 'bg-white' : 'bg-slate-50'}>
                  <td className="px-3 py-2 text-black">{student.student_id}</td>
                  <td className="px-3 py-2 text-black">{student.name}</td>
                  <td className="px-3 py-2 text-black">{student.roll_number}</td>
                  <td className="px-3 py-2 text-black">{student.department}</td>
                  <td className="px-3 py-2 text-center text-black">{student.year}</td>
                  <td className="px-3 py-2 text-center text-black">{student.section}</td>
                  <td className="px-3 py-2 text-center">
                    {student.face_enrolled ? (
                      <span className="px-2 py-1 bg-green-100 text-green-700 rounded text-xs">Yes</span>
                    ) : (
                      <span className="px-2 py-1 bg-red-100 text-red-700 rounded text-xs">No</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {students.length > 50 && (
            <p className="text-sm text-slate-600 mt-4 text-center">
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
