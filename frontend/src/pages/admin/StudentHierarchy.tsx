import { useEffect, useMemo, useState } from 'react';
import {
  BookOpen,
  Calendar,
  Download,
  School,
  Search,
  Users,
} from 'lucide-react';
import { loadHierarchy, type EnrollmentStudent } from '@/dataLoader';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';

function downloadTextFile(fileName: string, content: string): void {
  const blob = new Blob([content], { type: 'text/csv;charset=utf-8' });
  const href = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = href;
  anchor.download = fileName;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(href);
}

export default function StudentHierarchy(): JSX.Element {
  const [selectedYear, setSelectedYear] = useState<string>('2025');
  const [selectedBranch, setSelectedBranch] = useState<string>('');
  const [selectedSection, setSelectedSection] = useState<string>('');
  const [query, setQuery] = useState('');

  const { hierarchy, rawByYear } = useMemo(() => loadHierarchy(), []);

  const years = useMemo(
    () => Object.keys(hierarchy).sort((a, b) => Number(b) - Number(a)),
    [hierarchy],
  );

  useEffect(() => {
    if (years.length > 0 && !years.includes(selectedYear)) {
      setSelectedYear(years[0]);
    }
  }, [selectedYear, years]);

  const currentYearData = useMemo(
    () => hierarchy[selectedYear] ?? {},
    [hierarchy, selectedYear],
  );
  const branches = useMemo(() => Object.keys(currentYearData).sort(), [currentYearData]);

  useEffect(() => {
    if (!selectedBranch || !branches.includes(selectedBranch)) {
      setSelectedBranch(branches[0] ?? '');
      setSelectedSection('');
    }
  }, [branches, selectedBranch]);

  const currentBranchData = useMemo(
    () => (selectedBranch ? currentYearData[selectedBranch] ?? {} : {}),
    [currentYearData, selectedBranch],
  );
  const sections = useMemo(() => Object.keys(currentBranchData).sort(), [currentBranchData]);

  useEffect(() => {
    if (!selectedSection || !sections.includes(selectedSection)) {
      setSelectedSection(sections[0] ?? '');
    }
  }, [sections, selectedSection]);

  const students = useMemo(
    () => (selectedSection ? currentBranchData[selectedSection] ?? [] : []),
    [currentBranchData, selectedSection],
  );

  const filteredStudents = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    if (!normalized) {
      return students;
    }
    return students.filter((student) => {
      return (
        student.student_id.toLowerCase().includes(normalized) ||
        student.roll_number.toLowerCase().includes(normalized) ||
        student.name.toLowerCase().includes(normalized)
      );
    });
  }, [students, query]);

  const handleExportAll = (): void => {
    Object.entries(rawByYear).forEach(([year, content]) => {
      downloadTextFile(`enrollment_${year}.csv`, content);
    });
  };

  const handleYearChange = (year: string): void => {
    setSelectedYear(year);
    setSelectedBranch('');
    setSelectedSection('');
  };

  const handleBranchChange = (branch: string): void => {
    setSelectedBranch(branch);
    setSelectedSection('');
  };

  return (
    <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs">
      <PageHeader
        title="Institutional Student Hierarchy Explorer"
        subtitle="Explore Academic Year → Engineering Department → Classroom Section enrollment hierarchy"
        actions={[
          <button
            key="export"
            type="button"
            onClick={handleExportAll}
            className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] px-4 py-2 text-xs font-sora font-semibold text-white shadow-md hover:scale-[1.02] cursor-pointer transition-all"
          >
            <Download className="h-4 w-4" />
            Export Hierarchy CSV
          </button>,
        ]}
      />

      {/* ── 1. Hero Student Hierarchy Banner ── */}
      <GlassCard className="py-3 px-4 sm:py-3.5 sm:px-5 relative overflow-hidden bg-gradient-to-r from-cyan-500/10 via-indigo-500/5 to-slate-100 dark:from-slate-900/90 dark:via-[#0a0f1e]/95 dark:to-slate-950/90 border border-slate-200 dark:border-white/10 shadow-md dark:shadow-xl">
        <div className="absolute -right-10 -top-10 w-36 h-36 bg-cyan-500/10 rounded-full blur-2xl pointer-events-none" />
        <div className="absolute -left-10 -bottom-10 w-36 h-36 bg-indigo-500/10 rounded-full blur-2xl pointer-events-none" />

        <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-cyan-500 to-indigo-600 p-0.5 shadow-md shadow-cyan-500/20 shrink-0">
              <div className="w-full h-full bg-white dark:bg-[#0a0f1e] rounded-[10px] flex items-center justify-center font-sora font-extrabold text-base text-cyan-600 dark:text-white">
                <School className="w-5 h-5 text-cyan-400" />
              </div>
            </div>

            <div>
              <div className="flex flex-wrap items-center gap-1.5 mb-0.5">
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-bold bg-cyan-100 dark:bg-cyan-500/20 text-cyan-700 dark:text-cyan-400 border border-cyan-300 dark:border-cyan-500/30 flex items-center gap-1">
                  <span className="w-1.5 h-1.5 rounded-full bg-cyan-400 animate-pulse" />
                  Hierarchical Index Synchronized
                </span>
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-medium bg-slate-200/60 dark:bg-white/5 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-white/10 flex items-center gap-1">
                  Academic Year {selectedYear}
                </span>
              </div>

              <h1 className="text-base sm:text-lg font-bold font-sora text-slate-900 dark:text-white tracking-tight leading-tight">
                Academic Cohort Tree & Roster Navigation
              </h1>
              <p className="text-[11px] sm:text-xs text-slate-600 dark:text-slate-400 mt-0.5 font-mono">
                Drill down into institutional batches, inspect section classroom assignments, and verify matriculation records.
              </p>
            </div>
          </div>
        </div>
      </GlassCard>

      {/* ── 2. Top Metric KPI Summary Cards ── */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-6">
        <GlassCard glow="cyan" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Academic Batches</span>
            <div className="p-2 rounded-xl bg-cyan-500/20 text-cyan-400"><Calendar className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-slate-900 dark:text-white">{years.length}</p>
        </GlassCard>

        <GlassCard glow="violet" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Departments in Batch</span>
            <div className="p-2 rounded-xl bg-indigo-500/20 text-indigo-400"><School className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-indigo-400">{branches.length}</p>
        </GlassCard>

        <GlassCard glow="green" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Sections in Dept</span>
            <div className="p-2 rounded-xl bg-emerald-500/20 text-emerald-400"><BookOpen className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-emerald-600 dark:text-[#00E896]">{sections.length}</p>
        </GlassCard>

        <GlassCard glow="amber" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Section Students</span>
            <div className="p-2 rounded-xl bg-amber-500/20 text-amber-400"><Users className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-amber-500">{students.length}</p>
        </GlassCard>
      </div>

      <div className="grid gap-6 lg:grid-cols-[280px_1fr]">
        <GlassCard className="p-4">
          <div className="space-y-6">
            <section>
              <h2 className="mb-3 flex items-center gap-2 text-xs font-sora font-bold uppercase tracking-wider text-slate-500">
                <Calendar className="h-4 w-4 text-[#0ea5e9]" />
                Academic Years
              </h2>
              <div className="space-y-1.5">
                {years.map((year) => {
                  const active = year === selectedYear;
                  return (
                    <button
                      key={year}
                      type="button"
                      onClick={() => handleYearChange(year)}
                      className={`flex w-full items-center justify-between rounded-xl px-3 py-2 text-left text-xs font-mono transition cursor-pointer ${
                        active
                          ? 'bg-[#0ea5e9]/20 text-[#0ea5e9] font-bold border border-[#0ea5e9]/40'
                          : 'bg-slate-100 dark:bg-white/5 text-slate-700 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-white/10'
                      }`}
                    >
                      <span className="inline-flex items-center gap-2">
                        <School className="h-4 w-4" />
                        {year}
                      </span>
                      <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-slate-200 dark:bg-white/10 text-slate-600 dark:text-slate-300">
                        {Object.keys(hierarchy[year] ?? {}).length} Depts
                      </span>
                    </button>
                  );
                })}
              </div>
            </section>

            <section>
              <h2 className="mb-3 flex items-center gap-2 text-xs font-sora font-bold uppercase tracking-wider text-slate-500">
                <BookOpen className="h-4 w-4 text-[#6366f1]" />
                Departments / Branches
              </h2>
              <div className="space-y-1.5">
                {branches.map((branch) => {
                  const active = branch === selectedBranch;
                  return (
                    <button
                      key={branch}
                      type="button"
                      onClick={() => handleBranchChange(branch)}
                      className={`w-full rounded-xl px-3 py-2 text-left text-xs font-mono transition cursor-pointer ${
                        active
                          ? 'bg-[#6366f1]/20 text-[#6366f1] font-bold border border-[#6366f1]/40'
                          : 'bg-slate-100 dark:bg-white/5 text-slate-700 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-white/10'
                      }`}
                    >
                      {branch}
                    </button>
                  );
                })}
              </div>
            </section>

            <section>
              <h2 className="mb-3 flex items-center gap-2 text-xs font-sora font-bold uppercase tracking-wider text-slate-500">
                <Users className="h-4 w-4 text-emerald-500" />
                Sections
              </h2>
              <div className="grid grid-cols-3 gap-2">
                {sections.map((section) => {
                  const active = section === selectedSection;
                  return (
                    <button
                      key={section}
                      type="button"
                      onClick={() => setSelectedSection(section)}
                      className={`rounded-xl px-2 py-2 text-xs font-bold font-mono transition cursor-pointer text-center ${
                        active
                          ? 'bg-emerald-500 text-white shadow-md'
                          : 'bg-slate-100 dark:bg-white/5 text-slate-700 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-white/10'
                      }`}
                    >
                      Sec {section}
                    </button>
                  );
                })}
              </div>
            </section>
          </div>
        </GlassCard>

        <GlassCard className="p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-4 pb-3 border-b border-slate-200 dark:border-white/10">
            <div>
              <h2 className="text-base font-bold font-sora text-slate-900 dark:text-white">
                {selectedYear} • {selectedBranch || '-'} • Section {selectedSection || '-'}
              </h2>
              <p className="text-xs text-slate-500">{filteredStudents.length} enrolled students in current view</p>
            </div>
            <label className="relative block w-full max-w-xs">
              <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Search ID, roll no, or name"
                className="w-full rounded-xl border border-slate-300 dark:border-white/15 bg-slate-100 dark:bg-white/5 py-2 pl-9 pr-3 text-xs text-slate-900 dark:text-white outline-none focus:border-[#0ea5e9]"
              />
            </label>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-xs font-mono text-left">
              <thead>
                <tr className="border-b border-slate-200 dark:border-white/10 text-slate-500 uppercase">
                  <th className="px-3 py-3">Student ID</th>
                  <th className="px-3 py-3">Name</th>
                  <th className="px-3 py-3">Roll No</th>
                  <th className="px-3 py-3">Branch</th>
                  <th className="px-3 py-3">Section</th>
                  <th className="px-3 py-3">DOB</th>
                  <th className="px-3 py-3">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-white/5">
                {filteredStudents.map((student: EnrollmentStudent) => (
                  <tr key={student.student_id} className="hover:bg-slate-100/50 dark:hover:bg-white/5 transition-colors">
                    <td className="px-3 py-3 font-bold text-slate-900 dark:text-white">{student.student_id}</td>
                    <td className="px-3 py-3 font-sora font-semibold text-slate-900 dark:text-white">{student.name}</td>
                    <td className="px-3 py-3 text-slate-600 dark:text-slate-300">{student.roll_number}</td>
                    <td className="px-3 py-3 text-[#0ea5e9]">{student.branch}</td>
                    <td className="px-3 py-3 text-[#6366f1]">{student.section}</td>
                    <td className="px-3 py-3 text-slate-500">{student.dob || '-'}</td>
                    <td className="px-3 py-3">
                      <span className="rounded-full bg-emerald-500/20 px-2.5 py-0.5 text-[10px] font-bold text-emerald-600 dark:text-[#00E896]">
                        Enrolled
                      </span>
                    </td>
                  </tr>
                ))}
                {filteredStudents.length === 0 && (
                  <tr>
                    <td className="px-3 py-10 text-center text-slate-500" colSpan={7}>
                      No students found for the current selection.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </GlassCard>
      </div>
    </div>
  );
}
