import { useEffect, useMemo, useState } from 'react';
import { format } from 'date-fns';
import {
  Calendar,
  CheckSquare,
  ClipboardCheck,
  GraduationCap,
  Layers,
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

export default function Attendance(): JSX.Element {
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

  const { data: sessions = [], isLoading: sessionsLoading } = useSessions({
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
    <div className="min-h-screen bg-[#0a0f1e] p-6 pb-20 text-slate-200 md:p-8">
      <div className="mx-auto max-w-7xl space-y-6">
        <div className="rounded-2xl border border-white/10 bg-white/5 p-6 backdrop-blur-xl">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h1 className="text-3xl font-bold text-white">Section Attendance</h1>
              <p className="mt-2 flex items-center text-sm text-slate-400">
                <Calendar className="mr-2 h-4 w-4" />
                Staff marking flow: Year / Department / Branch / Section / Submit
              </p>
            </div>
            <div className="rounded-xl border border-cyan/30 bg-cyan/10 px-4 py-3 text-sm text-cyan">
              Date: {format(new Date(selectedDate), 'dd MMM yyyy')}
            </div>
          </div>
        </div>

        <div className="grid gap-6 lg:grid-cols-[320px_1fr]">
          <aside className="space-y-4 rounded-2xl border border-white/10 bg-white/5 p-4 backdrop-blur-xl">
            <div>
              <label className="mb-2 block text-xs uppercase tracking-wide text-slate-400">Attendance Date</label>
              <input
                type="date"
                value={selectedDate}
                onChange={(event) => setSelectedDate(event.target.value)}
                className="w-full rounded-xl border border-white/10 bg-[#0a0f1e]/70 px-3 py-2 text-sm text-white outline-none ring-cyan/50 focus:ring"
              />
            </div>

            <div>
              <label className="mb-2 block text-xs uppercase tracking-wide text-slate-400">Year</label>
              <select
                value={selectedYear}
                onChange={(event) => setSelectedYear(event.target.value)}
                className="w-full rounded-xl border border-white/10 bg-[#0a0f1e]/70 px-3 py-2 text-sm text-white outline-none ring-cyan/50 focus:ring"
              >
                {years.map((year) => (
                  <option key={year} value={year}>
                    {year}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="mb-2 block text-xs uppercase tracking-wide text-slate-400">Department</label>
              <select
                value={selectedDepartment}
                onChange={(event) => setSelectedDepartment(event.target.value)}
                className="w-full rounded-xl border border-white/10 bg-[#0a0f1e]/70 px-3 py-2 text-sm text-white outline-none ring-cyan/50 focus:ring"
              >
                {departments.map((department) => (
                  <option key={department} value={department}>
                    {department}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="mb-2 block text-xs uppercase tracking-wide text-slate-400">Branch</label>
              <select
                value={selectedBranch}
                onChange={(event) => setSelectedBranch(event.target.value)}
                className="w-full rounded-xl border border-white/10 bg-[#0a0f1e]/70 px-3 py-2 text-sm text-white outline-none ring-cyan/50 focus:ring"
              >
                {branches.map((branch) => (
                  <option key={branch} value={branch}>
                    {branch}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="mb-2 block text-xs uppercase tracking-wide text-slate-400">Section</label>
              <select
                value={selectedSection}
                onChange={(event) => setSelectedSection(event.target.value)}
                className="w-full rounded-xl border border-white/10 bg-[#0a0f1e]/70 px-3 py-2 text-sm text-white outline-none ring-cyan/50 focus:ring"
              >
                {sections.map((section) => (
                  <option key={section} value={section}>
                    {section}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="mb-2 block text-xs uppercase tracking-wide text-slate-400">Session</label>
              <select
                value={selectedSessionId}
                onChange={(event) => setSelectedSessionId(event.target.value)}
                className="w-full rounded-xl border border-white/10 bg-[#0a0f1e]/70 px-3 py-2 text-sm text-white outline-none ring-cyan/50 focus:ring"
              >
                <option value="">Select session for submit</option>
                {sessions.map((session) => (
                  <option key={session.id} value={session.id}>
                    {session.subject_name || session.subject_code} | {session.section} | {session.session_type}
                  </option>
                ))}
              </select>
              {sessionsLoading && <p className="mt-2 text-xs text-slate-500">Loading sessions...</p>}
            </div>

            <div>
              <label className="mb-2 block text-xs uppercase tracking-wide text-slate-400">Manual Session ID</label>
              <input
                value={manualSessionId}
                onChange={(event) => setManualSessionId(event.target.value)}
                placeholder="Paste UUID if session is missing"
                className="w-full rounded-xl border border-white/10 bg-[#0a0f1e]/70 px-3 py-2 text-sm text-white outline-none ring-cyan/50 placeholder:text-slate-500 focus:ring"
              />
            </div>
          </aside>

          <section className="space-y-4 rounded-2xl border border-white/10 bg-white/5 p-4 backdrop-blur-xl">
            <div className="grid gap-3 md:grid-cols-4">
              <div className="rounded-xl border border-white/10 bg-[#0a0f1e]/60 p-3">
                <p className="text-xs uppercase tracking-wide text-slate-400">Selected</p>
                <p className="mt-1 text-sm text-white">
                  {selectedYear} / {selectedDepartment || '-'} / {selectedBranch || '-'} / {selectedSection || '-'}
                </p>
              </div>
              <div className="rounded-xl border border-white/10 bg-[#0a0f1e]/60 p-3">
                <p className="text-xs uppercase tracking-wide text-slate-400">Total</p>
                <p className="mt-1 flex items-center gap-2 text-xl font-semibold text-white">
                  <Users className="h-4 w-4 text-cyan" />
                  {students.length}
                </p>
              </div>
              <div className="rounded-xl border border-emerald-400/30 bg-emerald-500/10 p-3">
                <p className="text-xs uppercase tracking-wide text-emerald-200">Present</p>
                <p className="mt-1 flex items-center gap-2 text-xl font-semibold text-emerald-200">
                  <CheckSquare className="h-4 w-4" />
                  {presentIds.length}
                </p>
              </div>
              <div className="rounded-xl border border-rose-400/30 bg-rose-500/10 p-3">
                <p className="text-xs uppercase tracking-wide text-rose-200">Absent</p>
                <p className="mt-1 flex items-center gap-2 text-xl font-semibold text-rose-200">
                  <ClipboardCheck className="h-4 w-4" />
                  {absentCount}
                </p>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3">
              <label className="relative block w-full max-w-md">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  placeholder="Search by name, roll no, or student ID"
                  className="w-full rounded-xl border border-white/10 bg-[#0a0f1e]/60 py-2 pl-9 pr-3 text-sm text-white outline-none ring-cyan/50 placeholder:text-slate-500 focus:ring"
                />
              </label>

              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => markAll(true)}
                  className="rounded-xl border border-emerald-400/40 bg-emerald-500/10 px-3 py-2 text-xs font-semibold text-emerald-200 hover:bg-emerald-500/20"
                >
                  Mark All Present
                </button>
                <button
                  type="button"
                  onClick={() => markAll(false)}
                  className="rounded-xl border border-rose-400/40 bg-rose-500/10 px-3 py-2 text-xs font-semibold text-rose-200 hover:bg-rose-500/20"
                >
                  Mark All Absent
                </button>
              </div>
            </div>

            <div className="overflow-x-auto rounded-xl border border-white/10">
              <table className="min-w-full divide-y divide-white/10 text-sm">
                <thead className="bg-[#0a0f1e]/70 text-left text-xs uppercase tracking-wider text-slate-400">
                  <tr>
                    <th className="px-3 py-3">Present</th>
                    <th className="px-3 py-3">Student</th>
                    <th className="px-3 py-3">Student ID</th>
                    <th className="px-3 py-3">Roll No</th>
                    <th className="px-3 py-3">Branch</th>
                    <th className="px-3 py-3">Section</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/5 bg-slate-900/20 text-slate-200">
                  {filteredStudents.map((student: EnrollmentStudent) => {
                    const isPresent = selection[student.student_id] ?? true;
                    return (
                      <tr key={student.student_id} className="hover:bg-white/5">
                        <td className="px-3 py-3">
                          <input
                            type="checkbox"
                            checked={isPresent}
                            onChange={() => toggleStudent(student.student_id)}
                            className="h-4 w-4 accent-cyan"
                            aria-label={`Mark ${student.name} as present`}
                          />
                        </td>
                        <td className="px-3 py-3 font-medium text-white">{student.name}</td>
                        <td className="px-3 py-3 font-mono text-xs">{student.student_id}</td>
                        <td className="px-3 py-3">{student.roll_number}</td>
                        <td className="px-3 py-3">
                          <span className="inline-flex items-center gap-1 rounded-full border border-cyan/30 bg-cyan/10 px-2 py-1 text-xs text-cyan">
                            <GraduationCap className="h-3 w-3" />
                            {student.branch}
                          </span>
                        </td>
                        <td className="px-3 py-3">
                          <span className="inline-flex items-center gap-1 rounded-full border border-white/15 bg-white/5 px-2 py-1 text-xs text-slate-200">
                            <Layers className="h-3 w-3" />
                            {student.section}
                          </span>
                        </td>
                      </tr>
                    );
                  })}

                  {filteredStudents.length === 0 && (
                    <tr>
                      <td colSpan={6} className="px-3 py-12 text-center text-sm text-slate-500">
                        No students found for the current filter.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-white/10 pt-3">
              <p className="text-sm text-slate-400">
                Submitting session: <span className="font-mono text-slate-200">{effectiveSessionId || 'not selected'}</span>
              </p>
              <button
                type="button"
                onClick={submitAttendance}
                disabled={isSubmitting || !effectiveSessionId || students.length === 0}
                className="inline-flex items-center gap-2 rounded-xl border border-cyan/40 bg-cyan/15 px-4 py-2 text-sm font-semibold text-cyan transition hover:bg-cyan/25 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <SendHorizontal className="h-4 w-4" />
                {isSubmitting ? 'Submitting...' : 'Submit Attendance'}
              </button>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}
