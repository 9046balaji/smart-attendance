import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';

import { format } from 'date-fns';
import {
  Calendar,
  Camera,
  CheckSquare,
  ClipboardCheck,
  Search,
  SendHorizontal,
  Users,
} from 'lucide-react';
import toast from 'react-hot-toast';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import { loadHierarchy, type EnrollmentStudent } from '@/dataLoader';
import { useSessions } from '@/hooks/useSessions';
import { VFSTR_BRANCHES } from '@/utils/constants';

type AttendanceSelection = Record<string, boolean>;

function normalizeForLookup(value: string): string {
  return value.toUpperCase().replace(/[^A-Z0-9]/g, '');
}

function inferDepartment(branch: string): string {
  const normalized = normalizeForLookup(branch);

  for (const item of VFSTR_BRANCHES) {
    if (
      normalizeForLookup(item.code) === normalized ||
      normalizeForLookup(item.name) === normalized
    ) {
      return item.school;
    }
  }

  if (normalized.includes('BIO')) {
    return 'BIOTECH';
  }
  if (normalized.includes('CHEM')) {
    return 'CHEM';
  }
  if (normalized.includes('CIVIL')) {
    return 'CIVIL';
  }
  if (normalized.includes('MECH') || normalized === 'RA') {
    return 'MECH';
  }
  if (normalized.includes('ECE')) {
    return 'ECE';
  }
  if (normalized.includes('EEE') || normalized === 'EE') {
    return 'EEE';
  }
  if (normalized.includes('CSE') || normalized.includes('CS') || normalized.includes('IT')) {
    return 'CSE';
  }

  return branch.toUpperCase();
}

function getYearLabel(batchYearStr: string): string {
  const batchYear = parseInt(batchYearStr, 10);
  if (isNaN(batchYear)) return batchYearStr;
  const currentDate = new Date();
  const currentAcademicYear = currentDate.getMonth() < 6 ? currentDate.getFullYear() - 1 : currentDate.getFullYear();
  const yearNumber = currentAcademicYear - batchYear + 1;
  
  if (yearNumber === 1) return '1st Year';
  if (yearNumber === 2) return '2nd Year';
  if (yearNumber === 3) return '3rd Year';
  if (yearNumber === 4) return '4th Year';
  
  return `${yearNumber}th Year (${batchYearStr})`;
}

function toScannerSectionId(branch: string, batchYear: string, section: string): string {
  const normalizedBranch = normalizeForLookup(branch);
  const branchAliases: Record<string, string> = {
    AIANDML: 'AIML',
  };

  /**
   * Dynamic study-year computation.
   * Academic year starts in July (month index 6).
   * Example: batchYear=2025, current date July 2026 → academicYear=2026 → study year = 2.
   */
  function batchYearToStudyYear(admissionYear: number): number {
    const now = new Date();
    const academicYear = now.getMonth() >= 6 ? now.getFullYear() : now.getFullYear() - 1;
    return Math.max(1, Math.min(4, academicYear - admissionYear + 1));
  }

  const canonicalBranch = branchAliases[normalizedBranch] ?? branch.toUpperCase();
  const batchNum = parseInt(batchYear, 10);
  const canonicalYear = isNaN(batchNum) ? batchYear : String(batchYearToStudyYear(batchNum));

  return `${canonicalBranch}-${canonicalYear}-${section}`;
}

export default function Attendance(): JSX.Element {
  const navigate = useNavigate();
  const [selectedDate, setSelectedDate] = useState(format(new Date(), 'yyyy-MM-dd'));
  const [selectedYear, setSelectedYear] = useState('2025');
  const [selectedDepartment, setSelectedDepartment] = useState('');
  const [selectedBranch, setSelectedBranch] = useState('');
  const [selectedSection, setSelectedSection] = useState('');
  const [selectedSessionId, setSelectedSessionId] = useState('');
  const [manualSessionId, setManualSessionId] = useState('');
  const [search, setSearch] = useState('');
  const [selection, setSelection] = useState<AttendanceSelection>({});
  const [isSubmitting, setIsSubmitting] = useState(false);

  const { hierarchy } = useMemo(() => loadHierarchy(), []);

  const years = useMemo(
    () => Object.keys(hierarchy).sort((a, b) => Number(b) - Number(a)),
    [hierarchy],
  );

  useEffect(() => {
    if (years.length > 0 && !years.includes(selectedYear)) {
      setSelectedYear(years[0]);
    }
  }, [selectedYear, years]);

  const currentYearData = useMemo(() => hierarchy[selectedYear] ?? {}, [hierarchy, selectedYear]);

  const departments = useMemo(() => {
    const set = new Set<string>();
    Object.keys(currentYearData).forEach((branch) => {
      set.add(inferDepartment(branch));
    });
    return Array.from(set).sort();
  }, [currentYearData]);

  useEffect(() => {
    if (!selectedDepartment || !departments.includes(selectedDepartment)) {
      setSelectedDepartment(departments[0] ?? '');
      setSelectedBranch('');
      setSelectedSection('');
    }
  }, [departments, selectedDepartment]);

  const branches = useMemo(
    () =>
      Object.keys(currentYearData)
        .filter((branch) => inferDepartment(branch) === selectedDepartment)
        .sort(),
    [currentYearData, selectedDepartment],
  );

  useEffect(() => {
    if (!selectedBranch || !branches.includes(selectedBranch)) {
      setSelectedBranch(branches[0] ?? '');
      setSelectedSection('');
    }
  }, [branches, selectedBranch]);

  const sections = useMemo(() => {
    if (!selectedBranch) {
      return [];
    }
    return Object.keys(currentYearData[selectedBranch] ?? {}).sort();
  }, [currentYearData, selectedBranch]);

  useEffect(() => {
    if (!selectedSection || !sections.includes(selectedSection)) {
      setSelectedSection(sections[0] ?? '');
    }
  }, [sections, selectedSection]);

  const students = useMemo(() => {
    if (!selectedBranch || !selectedSection) {
      return [];
    }
    return currentYearData[selectedBranch]?.[selectedSection] ?? [];
  }, [currentYearData, selectedBranch, selectedSection]);

  useEffect(() => {
    setSelection((prev) => {
      const next: AttendanceSelection = {};
      students.forEach((student) => {
        next[student.student_id] = prev[student.student_id] ?? true;
      });
      return next;
    });
  }, [students]);

  const filteredStudents = useMemo(() => {
    const needle = search.trim().toLowerCase();
    if (!needle) {
      return students;
    }
    return students.filter((student) => {
      return (
        student.name.toLowerCase().includes(needle) ||
        student.student_id.toLowerCase().includes(needle) ||
        student.roll_number.toLowerCase().includes(needle)
      );
    });
  }, [search, students]);

  const presentIds = useMemo(
    () => students.filter((student) => selection[student.student_id]).map((student) => student.student_id),
    [selection, students],
  );

  const absentCount = Math.max(0, students.length - presentIds.length);

  const { data: sessions = [], isLoading: _sessionsLoading } = useSessions({
    date: selectedDate,
    year: Number(selectedYear),
    section: selectedSection || undefined,
    department: selectedBranch || undefined,
  });

  const effectiveSessionId = manualSessionId.trim() || selectedSessionId;

  useEffect(() => {
    if (selectedSessionId && !sessions.some((session) => session.id === selectedSessionId)) {
      setSelectedSessionId('');
    }
  }, [selectedSessionId, sessions]);

  const markAll = (present: boolean): void => {
    setSelection((prev) => {
      const next = { ...prev };
      students.forEach((student) => {
        next[student.student_id] = present;
      });
      return next;
    });
  };

  const toggleStudent = (studentId: string): void => {
    setSelection((prev) => ({ ...prev, [studentId]: !prev[studentId] }));
  };

  const submitAttendance = async (): Promise<void> => {
    if (!effectiveSessionId) {
      toast.error('Select a session or enter a session ID first.');
      return;
    }
    if (students.length === 0) {
      toast.error('No students available for the selected section.');
      return;
    }
    if (presentIds.length === 0) {
      toast.error('At least one student must be marked present.');
      return;
    }

    try {
      setIsSubmitting(true);
      const response = await api.post(ENDPOINTS.ATTENDANCE.MARK_BULK, {
        session_id: effectiveSessionId,
        present_student_ids: presentIds,
        marked_via: 'bulk',
      });

      const payload = response.data as { marked?: number; updated?: number; errors?: unknown[] };
      const marked = payload.marked ?? 0;
      const updated = payload.updated ?? 0;
      const errors = payload.errors?.length ?? 0;

      toast.success(
        `Attendance submitted. Marked: ${marked}, Updated: ${updated}${
          errors > 0 ? `, Errors: ${errors}` : ''
        }`,
      );
    } catch {
      toast.error('Unable to submit attendance. Verify session ID and try again.');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-50 via-white to-blue-50 text-black p-5 pb-16 md:p-8 font-sans">
      <div className="mx-auto max-w-7xl space-y-5">
        <div className="group rounded-2xl border border-slate-200 bg-white p-5 backdrop-blur-2xl shadow-lg ring-1 ring-blue-500/10 relative overflow-hidden">
          <div className="absolute inset-0 bg-gradient-to-r from-blue-500/5 to-transparent blur-xl opacity-75 group-hover:opacity-100 transition-opacity duration-700" />
          <div className="relative flex flex-wrap items-center justify-between gap-4">
            <div>
              <h1 className="text-2xl font-bold font-sora bg-gradient-to-r from-black via-blue-600 to-slate-700 bg-clip-text text-transparent drop-shadow-sm mb-1">Section Attendance</h1>
              <p className="flex items-center text-sm text-slate-700">
                <Calendar className="mr-2 h-4 w-4 text-blue-500" />
                Staff marking flow: Year → Department → Branch → Section → Submit
              </p>
            </div>
            <div className="rounded-xl border border-blue-200 bg-gradient-to-r from-blue-50 to-blue-100/50 px-4 py-2.5 text-sm font-semibold text-blue-700 shadow-md ring-1 ring-blue-500/10 backdrop-blur-xl">
              📅 Date: <span className="font-mono ml-1">{format(new Date(selectedDate), 'dd MMM yyyy')}</span>
            </div>
          </div>
        </div>

        <div className="grid gap-5 lg:grid-cols-[280px_1fr]">
          <aside className="space-y-4 rounded-2xl border border-slate-200 bg-white p-4 backdrop-blur-2xl shadow-lg ring-1 ring-slate-200 transition-all duration-500 group">
            <div>
              <label className="mb-2 block text-[10px] uppercase tracking-wider font-semibold text-slate-700">📅 Attendance Date</label>

              <input
                type="date"
                value={selectedDate}
                onChange={(event) => setSelectedDate(event.target.value)}
                className="w-full rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-black outline-none ring-blue-500/30 focus:ring-2 focus:ring-blue-400/50 focus:shadow-lg focus:shadow-blue-500/20 transition-all duration-300 hover:border-blue-400 hover:bg-blue-50 placeholder:text-slate-400"
              />
            </div>
            <div>
              <label className="mb-2 block text-[10px] uppercase tracking-wider font-semibold text-slate-700">📚 Year</label>

              <select
                value={selectedYear}
                onChange={(event) => setSelectedYear(event.target.value)}
                className="w-full rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-black outline-none ring-blue-500/30 focus:ring-2 focus:ring-blue-400/50 focus:shadow-lg focus:shadow-blue-500/20 transition-all duration-300 hover:border-blue-400 hover:bg-blue-50"
              >
                {years.map((year) => (
                  <option key={year} value={year} className="bg-white text-black">
                    {getYearLabel(year)} ({year})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="mb-2 block text-[10px] uppercase tracking-wider font-semibold text-slate-700">🏛️ Department</label>

              <select
                value={selectedDepartment}
                onChange={(event) => setSelectedDepartment(event.target.value)}
                className="w-full rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-black outline-none ring-blue-500/30 focus:ring-2 focus:ring-blue-400/50 focus:shadow-lg focus:shadow-blue-500/20 transition-all duration-300 hover:border-blue-400 hover:bg-blue-50"
              >
                {departments.map((dept) => (
                  <option key={dept} value={dept} className="bg-white text-black">
                    {dept}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="mb-2 block text-[10px] uppercase tracking-wider font-semibold text-slate-700">🌿 Branch</label>

              <select
                value={selectedBranch}
                onChange={(event) => setSelectedBranch(event.target.value)}
                className="w-full rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-black outline-none ring-blue-500/30 focus:ring-2 focus:ring-blue-400/50 focus:shadow-lg focus:shadow-blue-500/20 transition-all duration-300 hover:border-blue-400 hover:bg-blue-50"
              >
                {branches.map((branch) => (
                  <option key={branch} value={branch} className="bg-white text-black">
                    {branch}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="mb-2 block text-[10px] uppercase tracking-wider font-semibold text-slate-700">📂 Section</label>

              <select
                value={selectedSection}
                onChange={(event) => setSelectedSection(event.target.value)}
                className="w-full rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-black outline-none ring-blue-500/30 focus:ring-2 focus:ring-blue-400/50 focus:shadow-lg focus:shadow-blue-500/20 transition-all duration-300 hover:border-blue-400 hover:bg-blue-50"
              >
                {sections.map((section) => (
                  <option key={section} value={section} className="bg-white text-black">
                    {section}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="mb-2 block text-[10px] uppercase tracking-wider font-semibold text-slate-700">🔑 Manual Session ID</label>


              <input
                value={manualSessionId}
                onChange={(event) => setManualSessionId(event.target.value)}
                placeholder="Paste UUID if session is missing"
                className="w-full rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-black outline-none ring-blue-500/30 focus:ring-2 focus:ring-blue-400/50 focus:shadow-lg focus:shadow-blue-500/20 transition-all duration-300 hover:border-blue-400 hover:bg-blue-50 placeholder:text-slate-400"
              />
            </div>
          </aside>

          <main className="space-y-5 rounded-2xl border border-slate-200 bg-white p-5 backdrop-blur-2xl shadow-lg ring-1 ring-slate-200 transition-all duration-500">
            <div className="grid gap-4 md:grid-cols-4 bg-slate-50 p-4 rounded-xl border border-slate-200 ring-1 ring-slate-100 shadow-lg">
              <div className="group rounded-xl border border-slate-200 bg-white p-4 text-center transition-all duration-500 hover:scale-105 hover:shadow-lg hover:shadow-blue-500/20">
                <p className="text-[10px] uppercase tracking-wider text-slate-700 mb-2 font-semibold">🎯 Selected</p>
                <p className="text-sm font-bold bg-gradient-to-r from-black to-blue-600 bg-clip-text text-transparent drop-shadow-sm">
                  {getYearLabel(selectedYear)} / {selectedDepartment || '-'} / {selectedBranch || '-'} / {selectedSection || '-'}
                </p>
              </div>
              <div className="group rounded-xl border border-slate-200 bg-white p-4 text-center transition-all duration-500 hover:scale-105 hover:shadow-lg hover:shadow-cyan-500/20">
                <p className="text-[10px] uppercase tracking-wider text-slate-700 mb-2 font-semibold">👥 Total</p>
                <p className="text-2xl font-bold text-black flex items-center justify-center gap-2">
                  <Users className="h-6 w-6 text-blue-500 drop-shadow-sm" />
                  {students.length}
                </p>
              </div>
              <div className="group rounded-xl border border-emerald-200 bg-gradient-to-br from-emerald-50 to-emerald-100/50 p-4 text-center transition-all duration-500 hover:scale-105 hover:shadow-lg hover:shadow-emerald-500/30 ring-1 ring-emerald-200">
                <p className="text-[10px] uppercase tracking-wider text-emerald-800 mb-2 font-semibold">✅ Present</p>
                <p className="text-2xl font-bold text-emerald-800 flex items-center justify-center gap-2">
                  <CheckSquare className="h-6 w-6 drop-shadow-sm" />
                  {presentIds.length}
                </p>
              </div>
              <div className="group rounded-xl border border-rose-200 bg-gradient-to-br from-rose-50 to-rose-100/50 p-4 text-center transition-all duration-500 hover:scale-105 hover:shadow-lg hover:shadow-rose-500/30 ring-1 ring-rose-200">
                <p className="text-[10px] uppercase tracking-wider text-rose-800 mb-2 font-semibold">❌ Absent</p>
                <p className="text-2xl font-bold text-rose-800 flex items-center justify-center gap-2">
                  <ClipboardCheck className="h-6 w-6 drop-shadow-sm" />
                  {absentCount}
                </p>
              </div>
            </div>

            <div className="grid gap-4 lg:grid-cols-3 bg-slate-50 backdrop-blur-xl p-4 rounded-xl border border-slate-200 ring-1 ring-slate-100 shadow-lg">
              <div className="relative col-span-2 lg:col-span-2">
                <Search className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 h-5 w-5 text-slate-400" />
                <input
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  placeholder="🔍 Search by name, roll no, or student ID..."
                  className="w-full rounded-xl border border-slate-300 bg-white pl-12 pr-4 py-3 text-base font-semibold text-black outline-none ring-blue-500/30 focus:ring-2 focus:ring-blue-400/50 focus:shadow-lg focus:shadow-blue-500/20 transition-all duration-300 hover:border-blue-400 hover:bg-blue-50 placeholder:text-slate-400"
                />
              </div>
              <div className="flex gap-3">
                <button
                  type="button"
                  onClick={() => markAll(true)}
                  className="flex-1 group rounded-xl border border-emerald-300 bg-gradient-to-r from-emerald-50 to-emerald-100 px-5 py-3 text-sm font-bold text-emerald-700 shadow-md ring-1 ring-emerald-200 hover:shadow-emerald-500/30 hover:scale-105 hover:from-emerald-100 hover:to-emerald-200 focus:ring-emerald-400/50 transition-all duration-300 active:scale-95 relative overflow-hidden"
                >
                  ✅ Mark All Present
                </button>
                <button
                  type="button"
                  onClick={() => markAll(false)}
                  className="flex-1 group rounded-xl border border-rose-300 bg-gradient-to-r from-rose-50 to-rose-100 px-5 py-3 text-sm font-bold text-rose-700 shadow-md ring-1 ring-rose-200 hover:shadow-rose-500/30 hover:scale-105 hover:from-rose-100 hover:to-rose-200 focus:ring-rose-400/50 transition-all duration-300 active:scale-95 relative overflow-hidden"
                >
                  ❌ Mark All Absent
                </button>
              </div>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6 gap-3 rounded-xl border border-slate-200 bg-white p-4 backdrop-blur-xl shadow-lg ring-1 ring-slate-100 overflow-x-auto max-h-[500px]">
              {filteredStudents.map((student: EnrollmentStudent) => {
                const isPresent = selection[student.student_id] ?? true;
                const isAbsent = !isPresent;
                return (
                  <div 
                    key={student.student_id} 
                    className={`group flex items-center gap-3 p-3 rounded-xl border-2 transition-all duration-300 cursor-pointer hover:scale-105 active:scale-100 shadow-md min-w-0 relative overflow-hidden ${
                      isPresent 
                        ? 'border-emerald-300 bg-gradient-to-br from-emerald-50 to-emerald-100 shadow-emerald-500/20 ring-1 ring-emerald-200 hover:shadow-emerald-500/30 hover:border-emerald-400' 
                        : 'border-rose-300 bg-gradient-to-br from-rose-50 to-rose-100 shadow-rose-500/20 ring-1 ring-rose-200 hover:shadow-rose-500/30 hover:border-rose-400'
                    }`}
                    onClick={() => toggleStudent(student.student_id)}
                  >
                    <input
                      type="checkbox"
                      checked={isAbsent}
                      onChange={() => toggleStudent(student.student_id)}
                      onClick={(e) => e.stopPropagation()}
                      className={`h-5 w-5 flex-shrink-0 rounded-lg transition-all duration-300 border-2 shadow-sm transform hover:scale-110 focus:scale-110 focus:ring-2 focus:ring-blue-500/40 ${
                        isAbsent 
                          ? 'accent-rose-500 border-rose-400 shadow-rose-500/30 bg-rose-500 hover:shadow-rose-500/40' 
                          : 'accent-emerald-500 border-emerald-400 shadow-emerald-500/30 bg-emerald-500 hover:shadow-emerald-500/40'
                      }`}
                      aria-label={`Mark ${student.name} as absent`}
                    />
                    <div className="min-w-0 flex-1">
                      <span className="font-mono text-[10px] font-bold text-black break-all leading-tight block group-hover:text-slate-800 drop-shadow-sm transition-colors duration-300" title={student.roll_number}>
                        {student.roll_number}
                      </span>


                    </div>
                    <div className={`w-2.5 h-2.5 rounded-full transition-all duration-300 ${
                      isPresent ? 'bg-emerald-500 shadow-emerald-500/30' : 'bg-rose-500 shadow-rose-500/30'
                    }`} />
                  </div>
                );
              })}
              {filteredStudents.length === 0 && (
                <div className="col-span-full py-12 text-center text-lg font-semibold text-black">
                  No students found for current filter. Try adjusting selection above.
                </div>
              )}
            </div>

            <div className="pt-4 border-t border-slate-200">
              <div className="flex flex-wrap items-center justify-between gap-4">
                <p className="text-base text-black font-mono">
                  Session: <span className="font-bold text-blue-600 text-lg">{effectiveSessionId || 'Select session'}</span>
                </p>
                <div className="flex items-center gap-3">
                  {selectedBranch && selectedSection && (
                    <button
                      type="button"
                      onClick={() => {
                        const sectionId = toScannerSectionId(selectedBranch, selectedYear, selectedSection);
                        navigate(`/attendance/scan?section=${encodeURIComponent(sectionId)}`);
                      }}
                      className="group relative inline-flex items-center gap-2 rounded-xl border-2 border-cyan-300 bg-gradient-to-r from-cyan-50 to-cyan-100 px-6 py-3 text-base font-bold text-cyan-700 shadow-lg ring-1 ring-cyan-200 hover:shadow-cyan-500/30 hover:scale-[1.03] hover:from-cyan-100 hover:to-cyan-200 transition-all duration-300 active:scale-[1.01] overflow-hidden"
                    >
                      <Camera className="h-5 w-5 group-hover:scale-110 transition-transform duration-300" />
                      📷 Scan with Camera
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={submitAttendance}
                    disabled={isSubmitting || !effectiveSessionId || students.length === 0}
                    className="group relative inline-flex items-center gap-2 rounded-xl border-2 border-blue-300 bg-gradient-to-r from-blue-50 to-blue-100 px-8 py-3 text-base font-bold text-blue-700 shadow-lg ring-1 ring-blue-200 hover:shadow-blue-500/30 hover:scale-[1.03] hover:from-blue-100 hover:to-blue-200 focus:ring-blue-400/50 transition-all duration-300 active:scale-[1.01] disabled:opacity-60 disabled:cursor-not-allowed overflow-hidden"
                  >
                    <SendHorizontal className="h-5 w-5 group-hover:rotate-12 transition-transform duration-300" />
                    {isSubmitting ? '⏳ Submitting...' : '🚀 Submit Attendance'}
                  </button>
                </div>
              </div>
            </div>
          </main>
        </div>
      </div>
    </div>
  );
}
