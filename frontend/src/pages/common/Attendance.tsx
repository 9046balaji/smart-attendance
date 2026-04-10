import { useMemo, useState } from 'react';
import { motion } from 'framer-motion';
import { Search, Filter, Download, UserCheck, UserX, Clock, Calendar } from 'lucide-react';
import { format } from 'date-fns';
import { useAttendanceEvents, useExportReport, type AttendanceFilters } from '@/hooks/useAttendance';
import { LTPBreakdown, type LTPSubjectBreakdown } from '@/components/charts/LTPBreakdown';

export default function Attendance() {
  const [searchQuery, setSearchQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('All');
  const [filters, setFilters] = useState<AttendanceFilters>({ page: 1, per_page: 25 });
  const { data, isLoading } = useAttendanceEvents(filters);
  const exportReport = useExportReport();

  const aggregateFilters = useMemo<AttendanceFilters>(
    () => ({
      date: filters.date,
      department: filters.department,
      year: filters.year,
      section: filters.section,
      search: filters.search,
      page: 1,
      per_page: 1,
    }),
    [filters.date, filters.department, filters.year, filters.section, filters.search],
  );

  const { data: presentTotals } = useAttendanceEvents({ ...aggregateFilters, status: 'present' });
  const { data: absentTotals } = useAttendanceEvents({ ...aggregateFilters, status: 'absent' });
  const { data: lateTotals } = useAttendanceEvents({ ...aggregateFilters, status: 'late' });

  const rows = data?.items ?? [];

  const filteredData = rows.filter((student) => {
    const name = (student.student_name || '').toLowerCase();
    const sid = student.student_id.toLowerCase();
    const matchesSearch = name.includes(searchQuery.toLowerCase()) || sid.includes(searchQuery.toLowerCase());
    const normalized = student.status === 'present' ? 'Present' : student.status === 'absent' ? 'Absent' : 'Late';
    const matchesStatus = statusFilter === 'All' || normalized === statusFilter;
    return matchesSearch && matchesStatus;
  });

  const presentCount = presentTotals?.total ?? rows.filter((s) => s.status === 'present').length;
  const absentCount = absentTotals?.total ?? rows.filter((s) => s.status === 'absent').length;
  const lateCount = lateTotals?.total ?? rows.filter((s) => s.status === 'late').length;

  const ltpSubjects = useMemo<LTPSubjectBreakdown[]>(() => {
    // TODO(api): Replace this placeholder once /attendance/events (or summary endpoint used by this page)
    // returns per-subject lecture/tutorial/practical counts for R22-compliant split visibility.
    return [
      {
        subject: 'R22 L/T/P split - pending API field',
        pendingApiField: true,
        lecture: { attended: 0, total: 0, percentage: 0, pendingApiField: true },
        tutorial: { attended: 0, total: 0, percentage: 0, pendingApiField: true },
        practical: { attended: 0, total: 0, percentage: 0, pendingApiField: true },
      },
    ];
  }, []);

  return (
    <div className="min-h-screen bg-[#0a0f1e] text-slate-200 p-8 pb-20 font-sans">
      <div className="max-w-7xl mx-auto space-y-8">
        
        {/* Header Area */}
        <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
          <div>
            <h1 className="text-3xl font-bold font-sora text-white">Live Attendance</h1>
            <p className="text-slate-400 mt-1 flex items-center">
              <Calendar className="w-4 h-4 mr-2" /> {format(new Date(), 'EEEE, MMMM do, yyyy')}
            </p>
          </div>
          <div className="flex gap-3 w-full md:w-auto">
             <button
               onClick={() =>
                 exportReport(filters as Record<string, unknown>, 'attendance_report.xlsx', {
                   page: 'attendance',
                   format: 'xlsx',
                 })
               }
               className="flex items-center px-4 py-2 bg-white/5 border border-white/10 rounded-xl hover:bg-white/10 transition-colors text-sm"
             >
               <Download className="w-4 h-4 mr-2" /> Export CSV
             </button>
             <button className="flex items-center px-4 py-2 bg-white/5 border border-white/10 rounded-xl hover:bg-white/10 transition-colors text-sm">
               <Filter className="w-4 h-4 mr-2" /> Filters
             </button>
          </div>
        </div>

        {/* Stats Row */}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          <div className="bg-white/5 border border-white/10 rounded-2xl p-5 backdrop-blur-xl">
             <p className="text-slate-400 text-sm font-medium">Total Students</p>
             <p className="text-3xl font-sora font-bold text-white mt-2">{data?.total ?? rows.length}</p>
          </div>
          <div className="bg-[#10b981]/10 border border-[#10b981]/20 rounded-2xl p-5 backdrop-blur-xl">
             <p className="text-[#10b981] flex items-center text-sm font-medium"><UserCheck className="w-4 h-4 mr-2" /> Present</p>
             <p className="text-3xl font-sora font-bold text-white mt-2">{presentCount}</p>
          </div>
          <div className="bg-[#ef4444]/10 border border-[#ef4444]/20 rounded-2xl p-5 backdrop-blur-xl">
             <p className="text-[#ef4444] flex items-center text-sm font-medium"><UserX className="w-4 h-4 mr-2" /> Absent</p>
             <p className="text-3xl font-sora font-bold text-white mt-2">{absentCount}</p>
          </div>
          <div className="bg-[#f59e0b]/10 border border-[#f59e0b]/20 rounded-2xl p-5 backdrop-blur-xl">
             <p className="text-[#f59e0b] flex items-center text-sm font-medium"><Clock className="w-4 h-4 mr-2" /> Late</p>
             <p className="text-3xl font-sora font-bold text-white mt-2">{lateCount}</p>
          </div>
        </div>

        {/* Filters and Search */}
        <div className="bg-white/5 border border-white/10 rounded-2xl p-6 backdrop-blur-xl">
          <div className="mb-6">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-lg font-semibold text-white">R22 L/T/P Breakdown</h2>
              <span className="text-xs px-2 py-1 rounded border border-amber-300/40 bg-amber-500/10 text-amber-200">
                pending API field
              </span>
            </div>
            <LTPBreakdown
              subjects={ltpSubjects}
              emptyMessage="L/T/P split unavailable for current dataset."
              compact
            />
          </div>

          <div className="flex flex-col md:flex-row gap-4 justify-between items-center mb-6">
            <div className="relative w-full md:w-96">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-400" />
              <input 
                id="attendance-search"
                name="attendance_search"
                type="text" 
                autoComplete="off"
                placeholder="Search by name or ID..." 
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="w-full bg-[#0a0f1e]/50 border border-white/10 rounded-xl py-2 pl-10 pr-4 text-slate-200 focus:outline-none focus:border-[#00d4ff] focus:ring-1 focus:ring-[#00d4ff]"
              />
            </div>
            
            <div className="flex items-center space-x-2 w-full md:w-auto">
              {['All', 'Present', 'Absent', 'Late'].map((status) => (
                <button
                  key={status}
                  onClick={() => {
                    setStatusFilter(status)
                    setFilters((prev) => ({ ...prev, status: status === 'All' ? undefined : status.toLowerCase(), page: 1 }))
                  }}
                  className={`px-4 py-2 rounded-xl text-sm transition-colors ${
                    statusFilter === status 
                    ? 'bg-[#00d4ff] text-[#0a0f1e] font-bold' 
                    : 'bg-white/5 text-slate-300 hover:bg-white/10 border border-white/10'
                  }`}
                >
                  {status}
                </button>
              ))}
            </div>
          </div>

          {/* Table */}
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm whitespace-nowrap">
              <thead>
                <tr className="border-b border-white/10 text-slate-400">
                  <th className="pb-3 px-4 font-medium">Student Info</th>
                  <th className="pb-3 px-4 font-medium">Status</th>
                  <th className="pb-3 px-4 font-medium">Time IN</th>
                  <th className="pb-3 px-4 font-medium">Match Confidence</th>
                  <th className="pb-3 px-4 font-medium">Method</th>
                </tr>
              </thead>
              <tbody className="text-slate-300 space-y-2">
                {filteredData.map((student, idx) => (
                  <motion.tr 
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: idx * 0.05 }}
                    key={student.id} 
                    className="border-b border-white/5 hover:bg-white/5 transition-colors group"
                  >
                    <td className="py-4 px-4">
                      <div className="flex items-center space-x-3">
                        <div className="w-8 h-8 rounded-full bg-gradient-to-br from-[#00d4ff] to-[#7c3aed] flex items-center justify-center text-white font-bold text-xs">
                          {(student.student_name || 'NA').split(' ').map(n => n[0]).join('')}
                        </div>
                        <div>
                          <p className="font-semibold text-slate-200">{student.student_name || 'Unknown'}</p>
                          <p className="text-xs text-slate-500">{student.student_id}</p>
                        </div>
                      </div>
                    </td>
                    <td className="py-4 px-4">
                      <span className={`px-3 py-1 rounded-full text-xs font-bold border ${
                        student.status === 'present' ? 'bg-[#10b981]/10 text-[#10b981] border-[#10b981]/20' :
                        student.status === 'absent' ? 'bg-[#ef4444]/10 text-[#ef4444] border-[#ef4444]/20' :
                        'bg-[#f59e0b]/10 text-[#f59e0b] border-[#f59e0b]/20'
                      }`}>
                        {student.status === 'present' ? 'Present' : student.status === 'absent' ? 'Absent' : 'Late'}
                      </span>
                    </td>
                    <td className="py-4 px-4 font-mono text-slate-400">{format(new Date(student.timestamp), 'hh:mm a')}</td>
                    <td className="py-4 px-4">
                      {student.confidence ? (
                        <div className="flex items-center space-x-2">
                          <div className="w-16 h-2 bg-white/10 rounded-full overflow-hidden">
                            <div 
                              className="h-full bg-[#00d4ff]" 
                              style={{ width: `${Math.min(100, Math.round(student.confidence * 100))}%` }}
                            />
                          </div>
                          <span className="text-xs text-slate-400">{(student.confidence * 100).toFixed(1)}%</span>
                        </div>
                      ) : '-'}
                    </td>
                    <td className="py-4 px-4 text-slate-400">{student.source}</td>
                  </motion.tr>
                ))}
                
                {!isLoading && filteredData.length === 0 && (
                  <tr>
                    <td colSpan={5} className="py-8 text-center text-slate-500">
                      No records found matching your filters.
                    </td>
                  </tr>
                )}
                {isLoading && (
                  <tr>
                    <td colSpan={5} className="py-8 text-center text-slate-500">Loading attendance records...</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          <div className="flex justify-end mt-4 gap-2">
            <button
              disabled={(data?.page ?? 1) <= 1}
              onClick={() => setFilters((prev) => ({ ...prev, page: (prev.page ?? 1) - 1 }))}
              className="px-3 py-1 rounded bg-white/5 border border-white/10 disabled:opacity-50"
            >
              Previous
            </button>
            <span className="px-3 py-1 text-sm text-slate-400">Page {data?.page ?? 1} / {data?.total_pages ?? 1}</span>
            <button
              disabled={(data?.page ?? 1) >= (data?.total_pages ?? 1)}
              onClick={() => setFilters((prev) => ({ ...prev, page: (prev.page ?? 1) + 1 }))}
              className="px-3 py-1 rounded bg-white/5 border border-white/10 disabled:opacity-50"
            >
              Next
            </button>
          </div>
        </div>

      </div>
    </div>
  );
}
