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
    <div className="space-y-6">
      <div className="rounded-2xl border border-white/10 bg-slate-900/60 p-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <p className="text-xs uppercase tracking-wider text-cyan">Student Hierarchy</p>
            <h1 className="mt-1 text-2xl font-bold text-white">{'Year -> Branch -> Section'}</h1>
            <p className="mt-1 text-sm text-gray-400">Browse and export enrollment-ready student data.</p>
          </div>
          <button
            type="button"
            onClick={handleExportAll}
            className="inline-flex items-center gap-2 rounded-xl border border-cyan/40 bg-cyan/10 px-4 py-2 text-sm font-semibold text-cyan hover:bg-cyan/20"
          >
            <Download className="h-4 w-4" />
            Export Clean CSVs
          </button>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-[280px_1fr]">
        <aside className="rounded-2xl border border-white/10 bg-slate-900/60 p-4">
          <div className="space-y-6">
            <section>
              <h2 className="mb-3 flex items-center gap-2 text-xs uppercase tracking-wide text-gray-400">
                <Calendar className="h-4 w-4" />
                Years
              </h2>
              <div className="space-y-2">
                {years.map((year) => {
                  const active = year === selectedYear;
                  return (
                    <button
                      key={year}
                      type="button"
                      onClick={() => handleYearChange(year)}
                      className={`flex w-full items-center justify-between rounded-xl px-3 py-2 text-left text-sm transition ${
                        active
                          ? 'bg-cyan/20 text-cyan'
                          : 'bg-slate-800/70 text-gray-300 hover:bg-slate-700/70'
                      }`}
                    >
                      <span className="inline-flex items-center gap-2">
                        <School className="h-4 w-4" />
                        {year}
                      </span>
                      <span className="text-xs text-gray-400">
                        {Object.keys(hierarchy[year] ?? {}).length}
                      </span>
                    </button>
                  );
                })}
              </div>
            </section>

            <section>
              <h2 className="mb-3 flex items-center gap-2 text-xs uppercase tracking-wide text-gray-400">
                <BookOpen className="h-4 w-4" />
                Branches
              </h2>
              <div className="space-y-2">
                {branches.map((branch) => {
                  const active = branch === selectedBranch;
                  return (
                    <button
                      key={branch}
                      type="button"
                      onClick={() => handleBranchChange(branch)}
                      className={`w-full rounded-xl px-3 py-2 text-left text-sm transition ${
                        active
                          ? 'bg-cyan/20 text-cyan'
                          : 'bg-slate-800/70 text-gray-300 hover:bg-slate-700/70'
                      }`}
                    >
                      {branch}
                    </button>
                  );
                })}
              </div>
            </section>

            <section>
              <h2 className="mb-3 flex items-center gap-2 text-xs uppercase tracking-wide text-gray-400">
                <Users className="h-4 w-4" />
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
                      className={`rounded-lg px-2 py-2 text-sm font-medium transition ${
                        active
                          ? 'bg-cyan text-slate-900'
                          : 'bg-slate-800/70 text-gray-300 hover:bg-slate-700/70'
                      }`}
                    >
                      {section}
                    </button>
                  );
                })}
              </div>
            </section>
          </div>
        </aside>

        <section className="rounded-2xl border border-white/10 bg-slate-900/60 p-4">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-4">
            <div>
              <h2 className="text-lg font-semibold text-white">
                {selectedYear} / {selectedBranch || '-'} / {selectedSection || '-'}
              </h2>
              <p className="text-sm text-gray-400">{filteredStudents.length} students in view</p>
            </div>
            <label className="relative block w-full max-w-md">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400" />
              <input
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Search by student ID, roll no, or name"
                className="w-full rounded-xl border border-white/10 bg-slate-800/60 py-2 pl-9 pr-3 text-sm text-white outline-none ring-cyan/50 placeholder:text-gray-500 focus:ring"
              />
            </label>
          </div>

          <div className="overflow-x-auto rounded-xl border border-white/10">
            <table className="min-w-full divide-y divide-white/10 text-sm">
              <thead className="bg-slate-800/70 text-left text-xs uppercase tracking-wider text-gray-400">
                <tr>
                  <th className="px-3 py-3">Student ID</th>
                  <th className="px-3 py-3">Name</th>
                  <th className="px-3 py-3">Roll No</th>
                  <th className="px-3 py-3">Branch</th>
                  <th className="px-3 py-3">Section</th>
                  <th className="px-3 py-3">DOB</th>
                  <th className="px-3 py-3">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/5 bg-slate-900/30 text-gray-200">
                {filteredStudents.map((student: EnrollmentStudent) => (
                  <tr key={student.student_id} className="hover:bg-slate-800/40">
                    <td className="px-3 py-3 font-mono text-xs">{student.student_id}</td>
                    <td className="px-3 py-3 font-medium">{student.name}</td>
                    <td className="px-3 py-3">{student.roll_number}</td>
                    <td className="px-3 py-3">{student.branch}</td>
                    <td className="px-3 py-3">{student.section}</td>
                    <td className="px-3 py-3">{student.dob || '-'}</td>
                    <td className="px-3 py-3">
                      <span className="rounded-full bg-emerald-500/20 px-2 py-1 text-xs font-semibold text-emerald-300">
                        Enrolled
                      </span>
                    </td>
                  </tr>
                ))}
                {filteredStudents.length === 0 && (
                  <tr>
                    <td className="px-3 py-10 text-center text-sm text-gray-400" colSpan={7}>
                      No students found for the current filter.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </div>
  );
}
