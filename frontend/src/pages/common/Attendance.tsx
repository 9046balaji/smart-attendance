import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';

import { format } from 'date-fns';
import {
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
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';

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

  const { data: sessions = [] } = useSessions({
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
    <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs">
      <PageHeader
        title="Section Attendance Operations Desk"
        subtitle={`Live attendance flow: ${getYearLabel(selectedYear)} • ${selectedDepartment || '-'} • Sec ${selectedSection || '-'}`}
        actions={[
          <div key="date" className="rounded-xl border border-slate-300 dark:border-white/10 bg-slate-100 dark:bg-white/5 px-4 py-2 text-xs font-sora font-semibold text-slate-700 dark:text-slate-300">
            {format(new Date(selectedDate), 'dd MMM yyyy')}
          </div>
        ]}
      />

      {/* ── 1. Hero Section Attendance Banner ── */}
      <GlassCard className="py-3 px-4 sm:py-3.5 sm:px-5 relative overflow-hidden bg-gradient-to-r from-cyan-500/10 via-indigo-500/5 to-slate-100 dark:from-slate-900/90 dark:via-[#0a0f1e]/95 dark:to-slate-950/90 border border-slate-200 dark:border-white/10 shadow-md dark:shadow-xl">
        <div className="absolute -right-10 -top-10 w-36 h-36 bg-cyan-500/10 rounded-full blur-2xl pointer-events-none" />
        <div className="absolute -left-10 -bottom-10 w-36 h-36 bg-emerald-500/10 rounded-full blur-2xl pointer-events-none" />

        <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-cyan-500 to-emerald-500 p-0.5 shadow-md shadow-cyan-500/20 shrink-0">
              <div className="w-full h-full bg-white dark:bg-[#0a0f1e] rounded-[10px] flex items-center justify-center font-sora font-extrabold text-base text-cyan-600 dark:text-white">
                <ClipboardCheck className="w-5 h-5 text-cyan-400" />
              </div>
            </div>

            <div>
              <div className="flex flex-wrap items-center gap-1.5 mb-0.5">
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-bold bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-400 border border-emerald-300 dark:border-emerald-500/30 flex items-center gap-1">
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                  Roster Verification Active
                </span>
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-medium bg-slate-200/60 dark:bg-white/5 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-white/10 flex items-center gap-1">
                  Manual Fallback & AI Stream Sync
                </span>
              </div>

              <h1 className="text-base sm:text-lg font-bold font-sora text-slate-900 dark:text-white tracking-tight leading-tight">
                Classroom Attendance Registry
              </h1>
              <p className="text-[11px] sm:text-xs text-slate-600 dark:text-slate-400 mt-0.5 font-mono">
                Mark student rolls, trigger edge biometric scanner sessions, and submit verified session records to the central database.
              </p>
            </div>
          </div>
        </div>
      </GlassCard>

      <div className="grid gap-6 lg:grid-cols-[280px_1fr]">
        <GlassCard className="p-4 space-y-4 font-mono text-xs">
          <div>
            <label className="mb-1 block text-[11px] uppercase tracking-wider font-bold text-slate-500">Attendance Date</label>
            <input
              type="date"
              value={selectedDate}
              onChange={(event) => setSelectedDate(event.target.value)}
              className="w-full rounded-xl border border-slate-300 dark:border-white/10 bg-slate-100 dark:bg-white/5 px-3 py-2 text-slate-900 dark:text-white focus:outline-none focus:border-cyan-400 transition-colors"
            />
          </div>
          <div>
            <label className="mb-1 block text-[11px] uppercase tracking-wider font-bold text-slate-500">Academic Year</label>
            <select
              value={selectedYear}
              onChange={(event) => setSelectedYear(event.target.value)}
              className="w-full rounded-xl border border-slate-300 dark:border-white/10 bg-slate-100 dark:bg-white/5 px-3 py-2 text-slate-900 dark:text-white focus:outline-none focus:border-cyan-400 cursor-pointer transition-colors"
            >
              {years.map((year) => (
                <option key={year} value={year} className="bg-white dark:bg-slate-900">
                  {getYearLabel(year)} ({year})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="mb-1 block text-[11px] uppercase tracking-wider font-bold text-slate-500">Department</label>
            <select
              value={selectedDepartment}
              onChange={(event) => setSelectedDepartment(event.target.value)}
              className="w-full rounded-xl border border-slate-300 dark:border-white/10 bg-slate-100 dark:bg-white/5 px-3 py-2 text-slate-900 dark:text-white focus:outline-none focus:border-cyan-400 cursor-pointer transition-colors"
            >
              {departments.map((dept) => (
                <option key={dept} value={dept} className="bg-white dark:bg-slate-900">
                  {dept}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="mb-1 block text-[11px] uppercase tracking-wider font-bold text-slate-500">Branch</label>
            <select
              value={selectedBranch}
              onChange={(event) => setSelectedBranch(event.target.value)}
              className="w-full rounded-xl border border-slate-300 dark:border-white/10 bg-slate-100 dark:bg-white/5 px-3 py-2 text-slate-900 dark:text-white focus:outline-none focus:border-cyan-400 cursor-pointer transition-colors"
            >
              {branches.map((branch) => (
                <option key={branch} value={branch} className="bg-white dark:bg-slate-900">
                  {branch}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="mb-1 block text-[11px] uppercase tracking-wider font-bold text-slate-500">Section</label>
            <select
              value={selectedSection}
              onChange={(event) => setSelectedSection(event.target.value)}
              className="w-full rounded-xl border border-slate-300 dark:border-white/10 bg-slate-100 dark:bg-white/5 px-3 py-2 text-slate-900 dark:text-white focus:outline-none focus:border-cyan-400 cursor-pointer transition-colors"
            >
              {sections.map((section) => (
                <option key={section} value={section} className="bg-white dark:bg-slate-900">
                  Section {section}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="mb-1 block text-[11px] uppercase tracking-wider font-bold text-slate-500">Manual Session ID</label>
            <input
              value={manualSessionId}
              onChange={(event) => setManualSessionId(event.target.value)}
              placeholder="Paste UUID if session missing"
              className="w-full rounded-xl border border-slate-300 dark:border-white/10 bg-slate-100 dark:bg-white/5 px-3 py-2 text-slate-900 dark:text-white focus:outline-none focus:border-cyan-400 transition-colors"
            />
          </div>
        </GlassCard>

        <main className="space-y-6">
          <div className="grid gap-4 md:grid-cols-3">
            <GlassCard className="p-4 text-center">
              <p className="text-[11px] uppercase tracking-wider text-slate-500 font-bold">Total Enrolled</p>
              <p className="text-2xl font-sora font-extrabold text-slate-900 dark:text-white mt-1 flex items-center justify-center gap-2">
                <Users className="h-5 w-5 text-[#0ea5e9]" />
                {students.length}
              </p>
            </GlassCard>
            <GlassCard className="p-4 text-center">
              <p className="text-[11px] uppercase tracking-wider text-slate-500 font-bold">Marked Present</p>
              <p className="text-2xl font-sora font-extrabold text-emerald-700 dark:text-emerald-400 mt-1 flex items-center justify-center gap-2">
                <CheckSquare className="h-5 w-5" />
                {presentIds.length}
              </p>
            </GlassCard>
            <GlassCard className="p-4 text-center">
              <p className="text-[11px] uppercase tracking-wider text-slate-500 font-bold">Marked Absent</p>
              <p className="text-2xl font-sora font-extrabold text-rose-500 mt-1 flex items-center justify-center gap-2">
                <ClipboardCheck className="h-5 w-5" />
                {absentCount}
              </p>
            </GlassCard>
          </div>

          <GlassCard className="p-4 space-y-4">
            <div className="flex flex-wrap gap-3 items-center justify-between">
              <div className="relative flex-1 min-w-[240px]">
                <Search className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
                <input
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  placeholder="Search by name, roll no, or ID..."
                  className="w-full rounded-xl border border-slate-300 dark:border-white/10 bg-slate-100 dark:bg-white/5 pl-9 pr-3 py-2 text-xs text-slate-900 dark:text-white outline-none focus:border-[#0ea5e9]"
                />
              </div>
              <div className="flex gap-2 font-sora">
                <button
                  type="button"
                  onClick={() => markAll(true)}
                  className="px-4 py-2 rounded-xl bg-emerald-50 dark:bg-emerald-500/15 border border-emerald-300 dark:border-emerald-500/30 text-emerald-700 dark:text-emerald-400 text-xs font-semibold cursor-pointer hover:bg-emerald-100 dark:hover:bg-emerald-500/25 transition-all"
                >
                  Mark All Present
                </button>
                <button
                  type="button"
                  onClick={() => markAll(false)}
                  className="px-4 py-2 rounded-xl bg-rose-500/15 border border-rose-500/30 text-rose-600 dark:text-rose-400 text-xs font-semibold cursor-pointer hover:bg-rose-500/25 transition-all"
                >
                  Mark All Absent
                </button>
              </div>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6 gap-3 max-h-[500px] overflow-y-auto pr-1">
              {filteredStudents.map((student: EnrollmentStudent) => {
                const isPresent = selection[student.student_id] ?? true;
                return (
                  <div 
                    key={student.student_id} 
                    className={`flex items-center justify-between p-3 rounded-xl border transition-all cursor-pointer select-none ${
                      isPresent 
                        ? 'bg-emerald-500/10 border-emerald-500/30 text-slate-900 dark:text-white' 
                        : 'bg-rose-500/10 border-rose-500/30 text-slate-900 dark:text-white'
                    }`}
                    onClick={() => toggleStudent(student.student_id)}
                  >
                    <div className="min-w-0 pr-1">
                      <span className="font-sora font-bold text-xs truncate block">{student.name}</span>
                      <span className="font-mono text-[10px] text-slate-500 truncate block">{student.roll_number}</span>
                    </div>
                    <span className={`text-[10px] font-bold uppercase px-2 py-0.5 rounded-full shrink-0 ${
                      isPresent ? 'bg-emerald-50 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-400 border border-emerald-200 dark:border-emerald-500/30' : 'bg-rose-50 dark:bg-rose-500/20 text-rose-700 dark:text-rose-400 border border-rose-200 dark:border-rose-500/30'
                    }`}>
                      {isPresent ? 'Present' : 'Absent'}
                    </span>
                  </div>
                );
              })}
              {filteredStudents.length === 0 && (
                <div className="col-span-full py-12 text-center text-slate-500">
                  No students found for current section selection.
                </div>
              )}
            </div>

            <div className="pt-4 border-t border-slate-200 dark:border-white/10 flex flex-wrap items-center justify-between gap-4">
              <p className="text-xs font-mono text-slate-500">
                Active Session: <strong className="text-slate-900 dark:text-white">{effectiveSessionId || 'Select session above'}</strong>
              </p>
              <div className="flex items-center gap-3 font-sora">
                {selectedBranch && selectedSection && (
                  <button
                    type="button"
                    onClick={() => {
                      const sectionId = toScannerSectionId(selectedBranch, selectedYear, selectedSection);
                      navigate(`/attendance/scan?section=${encodeURIComponent(sectionId)}`);
                    }}
                    className="flex items-center gap-2 rounded-xl border border-cyan-500/30 bg-cyan-500/15 px-4 py-2 text-xs font-semibold text-cyan-600 dark:text-cyan-400 hover:bg-cyan-500/25 cursor-pointer transition-all"
                  >
                    <Camera className="h-4 w-4" />
                    Scan Face Stream
                  </button>
                )}
                <button
                  type="button"
                  onClick={submitAttendance}
                  disabled={isSubmitting || !effectiveSessionId || students.length === 0}
                  className="flex items-center gap-2 rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] px-6 py-2 text-xs font-semibold text-white shadow-md disabled:opacity-50 cursor-pointer transition-all"
                >
                  <SendHorizontal className="h-4 w-4" />
                  {isSubmitting ? 'Submitting…' : 'Submit Attendance'}
                </button>
              </div>
            </div>
          </GlassCard>
        </main>
      </div>
    </div>
  );
}
