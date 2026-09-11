import { useState, useMemo } from 'react';
import GlassCard from '@/components/ui/GlassCard';
import { AttendanceDonut } from '@/components/charts/AttendanceDonut';
import AttendanceRow, { AttendanceRowData } from '@/components/features/AttendanceRow';
import { Search, Download, Filter, CalendarCheck } from 'lucide-react';
import * as XLSX from 'xlsx';

const MOCK_HISTORY_ROWS: AttendanceRowData[] = [
  { id: '1', subject_name: 'Deep Learning & Neural Networks', subject_code: 'CS401', date: '2026-08-20', time: '09:00 AM - 10:00 AM', status: 'present', face_verified: true, location: 'Lab 4', faculty: 'Dr. K. Srinivas' },
  { id: '2', subject_name: 'Computer Vision & SCRFD Detection', subject_code: 'CS402', date: '2026-08-20', time: '10:15 AM - 11:15 AM', status: 'present', face_verified: true, location: 'LH-204', faculty: 'Prof. M. Venu' },
  { id: '3', subject_name: 'Vector Databases & FAISS Indexing', subject_code: 'CS403', date: '2026-08-19', time: '11:30 AM - 12:30 PM', status: 'present', face_verified: true, location: 'Lab 2', faculty: 'Dr. P. Radhika' },
  { id: '4', subject_name: 'Distributed Cloud Microservices', subject_code: 'CS404', date: '2026-08-19', time: '02:00 PM - 03:30 PM', status: 'od_present', face_verified: false, location: 'Seminar Hall B', faculty: 'Dr. S. Ramesh' },
  { id: '5', subject_name: 'Natural Language Processing & LLMs', subject_code: 'CS405', date: '2026-08-18', time: '09:00 AM - 10:00 AM', status: 'absent', face_verified: false, location: 'LH-101', faculty: 'Prof. G. Anitha' },
  { id: '6', subject_name: 'Deep Learning & Neural Networks', subject_code: 'CS401', date: '2026-08-18', time: '10:15 AM - 11:15 AM', status: 'present', face_verified: true, location: 'Lab 4', faculty: 'Dr. K. Srinivas' },
  { id: '7', subject_name: 'Computer Vision & SCRFD Detection', subject_code: 'CS402', date: '2026-08-17', time: '11:30 AM - 12:30 PM', status: 'present', face_verified: true, location: 'LH-204', faculty: 'Prof. M. Venu' },
  { id: '8', subject_name: 'Vector Databases & FAISS Indexing', subject_code: 'CS403', date: '2026-08-17', time: '02:00 PM - 03:30 PM', status: 'late', face_verified: true, location: 'Lab 2', faculty: 'Dr. P. Radhika' },
];

export default function HistoryPage() {
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [subjectFilter, setSubjectFilter] = useState<string>('all');
  const [currentPage, setCurrentPage] = useState(1);
  const itemsPerPage = 6;

  // Filtered rows calculation
  const filteredRows = useMemo(() => {
    return MOCK_HISTORY_ROWS.filter((row) => {
      const matchesSearch =
        row.subject_name.toLowerCase().includes(search.toLowerCase()) ||
        (row.subject_code && row.subject_code.toLowerCase().includes(search.toLowerCase())) ||
        row.faculty?.toLowerCase().includes(search.toLowerCase());

      const matchesStatus =
        statusFilter === 'all'
          ? true
          : statusFilter === 'present'
          ? row.status === 'present' || row.status === 'od_present'
          : row.status === statusFilter;

      const matchesSubject =
        subjectFilter === 'all' ? true : row.subject_code === subjectFilter;

      return matchesSearch && matchesStatus && matchesSubject;
    });
  }, [search, statusFilter, subjectFilter]);

  // Pagination
  const totalPages = Math.ceil(filteredRows.length / itemsPerPage) || 1;
  const paginatedRows = useMemo(() => {
    const start = (currentPage - 1) * itemsPerPage;
    return filteredRows.slice(start, start + itemsPerPage);
  }, [filteredRows, currentPage]);

  // Export CSV / XLSX
  const exportCSV = () => {
    const exportData = filteredRows.map((r) => ({
      'Subject Code': r.subject_code ?? '',
      Subject: r.subject_name,
      Date: r.date,
      Time: r.time,
      Status: r.status.toUpperCase(),
      'Face Verified': r.face_verified ? 'Yes' : 'No',
      Faculty: r.faculty ?? '',
      Location: r.location ?? '',
    }));

    const worksheet = XLSX.utils.json_to_sheet(exportData);
    const workbook = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(workbook, worksheet, 'Attendance History');
    XLSX.writeFile(workbook, `VFSTR_Attendance_History_${new Date().toISOString().split('T')[0]}.xlsx`);
  };

  return (
    <div className="space-y-6">
      {/* Header with Month Summary Donut Chart */}
      <GlassCard className="p-6">
        <div className="grid grid-cols-1 md:grid-cols-12 gap-6 items-center">
          <div className="md:col-span-6 space-y-2">
            <div className="flex items-center gap-2">
              <CalendarCheck className="size-icon-section text-cyan-600 dark:text-[#00D4FF]" />
              <h2 className="text-xl font-sora font-bold text-slate-900 dark:text-white">Attendance History & Audit</h2>
            </div>
            <p className="text-xs text-slate-600 dark:text-slate-300 font-mono leading-relaxed">
              Complete record of classroom sessions, timestamped logs, and biometric face verification status at VFSTR.
            </p>
          </div>

          <div className="md:col-span-6 flex justify-center md:justify-end">
            <AttendanceDonut present={32} absent={4} late={2} override={2} size="sm" showLegend />
          </div>
        </div>
      </GlassCard>

      {/* Filter Bar & Export Actions */}
      <GlassCard className="p-4">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="flex flex-wrap items-center gap-3 flex-1">
            {/* Search Input */}
            <div className="relative flex-1 min-w-[200px]">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400 dark:text-slate-500" />
              <input
                type="text"
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setCurrentPage(1);
                }}
                placeholder="Search subject or code..."
                className="w-full bg-slate-100 dark:bg-white/[0.05] border border-slate-300 dark:border-white/10 rounded-xl py-2 pl-9 pr-4 text-xs text-slate-900 dark:text-white placeholder:text-slate-400 dark:placeholder:text-slate-500 focus:outline-none focus:border-[#0ea5e9]"
              />
            </div>

            {/* Status Filter */}
            <div className="flex items-center gap-1.5 bg-slate-100 dark:bg-white/[0.05] border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-xs text-slate-800 dark:text-white">
              <Filter className="w-3.5 h-3.5 text-indigo-600 dark:text-[#6C63FF]" />
              <select
                value={statusFilter}
                onChange={(e) => {
                  setStatusFilter(e.target.value);
                  setCurrentPage(1);
                }}
                className="bg-transparent text-slate-900 dark:text-white focus:outline-none font-mono cursor-pointer"
              >
                <option value="all" className="bg-white dark:bg-[#0A0E1A] text-slate-900 dark:text-white">All Statuses</option>
                <option value="present" className="bg-white dark:bg-[#0A0E1A] text-slate-900 dark:text-white">Present Only</option>
                <option value="absent" className="bg-white dark:bg-[#0A0E1A] text-slate-900 dark:text-white">Absent Only</option>
                <option value="late" className="bg-white dark:bg-[#0A0E1A] text-slate-900 dark:text-white">Late Only</option>
              </select>
            </div>

            {/* Subject Filter */}
            <div className="flex items-center gap-1.5 bg-slate-100 dark:bg-white/[0.05] border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-xs text-slate-800 dark:text-white">
              <select
                value={subjectFilter}
                onChange={(e) => {
                  setSubjectFilter(e.target.value);
                  setCurrentPage(1);
                }}
                className="bg-transparent text-slate-900 dark:text-white focus:outline-none font-mono cursor-pointer"
              >
                <option value="all" className="bg-white dark:bg-[#0A0E1A] text-slate-900 dark:text-white">All Subjects</option>
                <option value="CS401" className="bg-white dark:bg-[#0A0E1A] text-slate-900 dark:text-white">CS401 - Deep Learning</option>
                <option value="CS402" className="bg-white dark:bg-[#0A0E1A] text-slate-900 dark:text-white">CS402 - Computer Vision</option>
                <option value="CS403" className="bg-white dark:bg-[#0A0E1A] text-slate-900 dark:text-white">CS403 - Vector Databases</option>
                <option value="CS404" className="bg-white dark:bg-[#0A0E1A] text-slate-900 dark:text-white">CS404 - Microservices</option>
                <option value="CS405" className="bg-white dark:bg-[#0A0E1A] text-slate-900 dark:text-white">CS405 - NLP & LLMs</option>
              </select>
            </div>
          </div>

          {/* Export CSV Button */}
          <button
            type="button"
            onClick={exportCSV}
            className="flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-sora font-semibold text-[#0ea5e9] bg-[#0ea5e9]/10 border border-[#0ea5e9]/30 hover:bg-[#0ea5e9]/20 cursor-pointer transition-all shadow-xs shrink-0"
          >
            <Download className="w-4 h-4" />
            <span>Export CSV / XLSX</span>
          </button>
        </div>
      </GlassCard>

      {/* History Table */}
      <GlassCard className="p-0 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-slate-200 dark:border-white/10 bg-slate-100 dark:bg-white/[0.02] text-xs font-mono font-semibold uppercase text-slate-600 dark:text-slate-400">
                <th className="py-3.5 px-4">Subject</th>
                <th className="py-3.5 px-4">Date</th>
                <th className="py-3.5 px-4">Time</th>
                <th className="py-3.5 px-4">Status</th>
                <th className="py-3.5 px-4">Verification</th>
              </tr>
            </thead>

            <tbody>
              {paginatedRows.length ? (
                paginatedRows.map((row, idx) => <AttendanceRow key={row.id} data={row} index={idx} />)
              ) : (
                <tr>
                  <td colSpan={5} className="py-12 text-center text-slate-500 font-mono text-sm">
                    No matching attendance logs found.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination Footer */}
        <div className="p-4 border-t border-slate-200 dark:border-white/10 flex items-center justify-between text-xs font-mono text-slate-600 dark:text-slate-400">
          <span>
            Showing Page {currentPage} of {totalPages} ({filteredRows.length} total entries)
          </span>

          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={currentPage === 1}
              onClick={() => setCurrentPage((p) => Math.max(p - 1, 1))}
              className="px-3 py-1.5 rounded-lg border border-slate-300 dark:border-white/10 bg-slate-100 dark:bg-white/5 hover:bg-slate-200 dark:hover:bg-white/10 disabled:opacity-40 cursor-pointer text-slate-800 dark:text-slate-200"
            >
              Previous
            </button>
            <button
              type="button"
              disabled={currentPage >= totalPages}
              onClick={() => setCurrentPage((p) => Math.min(p + 1, totalPages))}
              className="px-3 py-1.5 rounded-lg border border-slate-300 dark:border-white/10 bg-slate-100 dark:bg-white/5 hover:bg-slate-200 dark:hover:bg-white/10 disabled:opacity-40 cursor-pointer text-slate-800 dark:text-slate-200"
            >
              Next
            </button>
          </div>
        </div>
      </GlassCard>
    </div>
  );
}
