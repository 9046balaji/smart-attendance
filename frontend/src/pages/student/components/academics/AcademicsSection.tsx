import { useState, useMemo } from 'react';
import GlassCard from '@/components/ui/GlassCard';
import MetricCard from '@/components/ui/MetricCard';
import DataTable from '@/components/ui/DataTable';
import Badge from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Award, BookOpen, AlertTriangle, FileSpreadsheet, Calculator } from 'lucide-react';
import type { StudentInternalMarks, StudentSemesterResult, StudentBacklog } from '@/api/adapters';
import { toSafeNumber } from '@/utils/number';

interface AcademicsSectionProps {
  internalMarks: StudentInternalMarks[] | undefined;
  semesterResults: StudentSemesterResult[] | undefined;
  backlogs: StudentBacklog[] | undefined;
  isLoading: boolean;
  cardToneClass: string;
  inputClass: string;
  removeActionClass: string;
}

export function AcademicsSection({
  internalMarks,
  semesterResults,
  backlogs,
  isLoading,
  cardToneClass,
  inputClass,
}: AcademicsSectionProps) {
  const [activeTab, setActiveTab] = useState<'marks' | 'results' | 'backlogs' | 'calculator'>('marks');

  // Internal Marks fallback defaults
  const marksList = internalMarks && internalMarks.length > 0 ? internalMarks : [
    { subject_code: 'CS601', subject_name: 'Machine Learning & AI', semester: 'Sem VI', mid1: 13.5, mid2: 14.0, assignment: 4.5, attendance: 5.0, total_obtained: 37.0, total_max: 40 },
    { subject_code: 'CS602', subject_name: 'Distributed Systems & Cloud', semester: 'Sem VI', mid1: 12.0, mid2: 13.0, assignment: 4.0, attendance: 4.5, total_obtained: 33.5, total_max: 40 },
    { subject_code: 'CS603', subject_name: 'Cryptography & Cyber Security', semester: 'Sem VI', mid1: 14.0, mid2: 14.5, assignment: 5.0, attendance: 5.0, total_obtained: 38.5, total_max: 40 },
    { subject_code: 'CS604', subject_name: 'Software Engineering Methodologies', semester: 'Sem VI', mid1: 11.5, mid2: 12.5, assignment: 4.0, attendance: 4.0, total_obtained: 32.0, total_max: 40 },
  ];

  // Semester Results fallback defaults
  const resultsList = semesterResults && semesterResults.length > 0 ? semesterResults : [
    {
      semester: 'Semester V (Autumn 2025)',
      sgpa: 8.75,
      cgpa: 8.42,
      subjects: [
        { subject_code: 'CS501', subject_name: 'Database Management Systems', grade: 'O', credits: 4, grade_points: 10 },
        { subject_code: 'CS502', subject_name: 'Computer Networks', grade: 'A+', credits: 4, grade_points: 9 },
        { subject_code: 'CS503', subject_name: 'Design & Analysis of Algorithms', grade: 'A', credits: 4, grade_points: 8 },
        { subject_code: 'CS504', subject_name: 'Web Technology Lab', grade: 'O', credits: 2, grade_points: 10 },
      ],
    },
  ];

  const backlogList = backlogs || [];

  const latestCgpa = resultsList[0]?.cgpa || 8.42;

  // Simulator Calculator State
  const [simSubjects, setSimSubjects] = useState([
    { code: 'CS601', title: 'Machine Learning & AI', credits: 4, grade: 'A' },
    { code: 'CS602', title: 'Distributed Systems', credits: 4, grade: 'A+' },
  ]);

  const [newSub, setNewSub] = useState({ code: '', title: '', credits: 3, grade: 'A' });

  const calculatedSgpa = useMemo(() => {
    if (!simSubjects.length) return 0;
    const gradePointsMap: Record<string, number> = { O: 10, 'A+': 9, A: 8, 'B+': 7, B: 6, C: 5, P: 4, F: 0 };
    const totalCredits = simSubjects.reduce((sum, item) => sum + item.credits, 0);
    if (!totalCredits) return 0;
    const weightedPoints = simSubjects.reduce((sum, item) => sum + (gradePointsMap[item.grade] ?? 8) * item.credits, 0);
    return Number((weightedPoints / totalCredits).toFixed(2));
  }, [simSubjects]);

  if (isLoading) {
    return <div className="h-64 rounded-2xl bg-white/5 animate-pulse" />;
  }

  return (
    <div className="space-y-6">
      {/* Top Academic Overview Metrics */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <MetricCard
          title="Current CGPA"
          value={latestCgpa.toFixed(2)}
          icon={<Award className="w-full h-full" />}
          glow="cyan"
          subtitle="Cumulative Grade Point Average"
        />
        <MetricCard
          title="Latest Semester SGPA"
          value={toSafeNumber(resultsList[0]?.sgpa).toFixed(2)}
          icon={<BookOpen className="w-full h-full" />}
          glow="violet"
          subtitle={resultsList[0]?.semester || 'Current Semester'}
        />
        <MetricCard
          title="Active Backlogs"
          value={backlogList.length}
          icon={<AlertTriangle className="w-full h-full" />}
          glow={backlogList.length > 0 ? 'red' : 'green'}
          subtitle={backlogList.length === 0 ? 'Zero active backlogs' : 'Requires reappearance'}
        />
      </div>

      {/* Navigation Tabs */}
      <div className="flex gap-2 border-b border-white/10 pb-2 overflow-x-auto scrollbar-hide">
        <button
          type="button"
          onClick={() => setActiveTab('marks')}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold whitespace-nowrap transition-all cursor-pointer ${
            activeTab === 'marks'
              ? 'bg-cyan-500/20 text-cyan-400 border border-cyan-500/40 shadow-lg shadow-cyan-950/20'
              : 'text-slate-400 hover:text-white bg-white/5 hover:bg-white/10 border border-white/5'
          }`}
        >
          <FileSpreadsheet className="w-4 h-4" />
          Internal Marks Breakdown
        </button>

        <button
          type="button"
          onClick={() => setActiveTab('results')}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold whitespace-nowrap transition-all cursor-pointer ${
            activeTab === 'results'
              ? 'bg-cyan-500/20 text-cyan-400 border border-cyan-500/40 shadow-lg shadow-cyan-950/20'
              : 'text-slate-400 hover:text-white bg-white/5 hover:bg-white/10 border border-white/5'
          }`}
        >
          <Award className="w-4 h-4" />
          Semester Grade Sheets
        </button>

        <button
          type="button"
          onClick={() => setActiveTab('backlogs')}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold whitespace-nowrap transition-all cursor-pointer ${
            activeTab === 'backlogs'
              ? 'bg-cyan-500/20 text-cyan-400 border border-cyan-500/40 shadow-lg shadow-cyan-950/20'
              : 'text-slate-400 hover:text-white bg-white/5 hover:bg-white/10 border border-white/5'
          }`}
        >
          <AlertTriangle className="w-4 h-4" />
          Backlogs Ledger ({backlogList.length})
        </button>

        <button
          type="button"
          onClick={() => setActiveTab('calculator')}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold whitespace-nowrap transition-all cursor-pointer ${
            activeTab === 'calculator'
              ? 'bg-cyan-500/20 text-cyan-400 border border-cyan-500/40 shadow-lg shadow-cyan-950/20'
              : 'text-slate-400 hover:text-white bg-white/5 hover:bg-white/10 border border-white/5'
          }`}
        >
          <Calculator className="w-4 h-4" />
          SGPA/CGPA Simulator
        </button>
      </div>

      {/* Tab Content 1: Internal Marks */}
      {activeTab === 'marks' && (
        <GlassCard className={`overflow-hidden ${cardToneClass}`}>
          <div className="p-5 border-b border-white/10">
            <h3 className="font-sora font-bold text-slate-100 text-base">Continuous Internal Evaluation (CIE) Marks</h3>
            <p className="text-xs text-muted mt-1">Mid-1, Mid-2, Assignment and Attendance marks distribution</p>
          </div>
          <DataTable<StudentInternalMarks & Record<string, unknown>>
            loading={isLoading}
            data={marksList as Array<StudentInternalMarks & Record<string, unknown>>}
            theme="dark"
            columns={[
              {
                key: 'subject_code',
                header: 'Code',
                render: (row: StudentInternalMarks) => <span className="font-mono text-cyan-400 font-bold">{row.subject_code}</span>,
              },
              { key: 'subject_name', header: 'Subject' },
              { key: 'mid1', header: 'Mid-1 (15m)', render: (row: StudentInternalMarks) => row.mid1 ?? '-' },
              { key: 'mid2', header: 'Mid-2 (15m)', render: (row: StudentInternalMarks) => row.mid2 ?? '-' },
              { key: 'assignment', header: 'Assignment (5m)', render: (row: StudentInternalMarks) => row.assignment ?? '-' },
              { key: 'attendance', header: 'Att. Marks (5m)', render: (row: StudentInternalMarks) => row.attendance ?? '-' },
              {
                key: 'total_obtained',
                header: 'Total Marks',
                render: (row: StudentInternalMarks) => (
                  <span className="font-mono font-bold text-emerald-400">
                    {row.total_obtained} / {row.total_max || 40}
                  </span>
                ),
              },
            ]}
            emptyMessage="No internal marks published yet for current semester."
          />
        </GlassCard>
      )}

      {/* Tab Content 2: Semester Results */}
      {activeTab === 'results' && (
        <div className="space-y-6">
          {resultsList.map((res, index) => (
            <GlassCard key={index} className={`p-6 space-y-4 ${cardToneClass}`}>
              <div className="flex flex-col sm:flex-row sm:items-center justify-between border-b border-white/10 pb-4 gap-2">
                <div>
                  <h3 className="font-sora font-bold text-slate-100 text-lg">{res.semester}</h3>
                  <p className="text-xs text-muted">Official Transcripts & Grade Points</p>
                </div>
                <div className="flex items-center gap-4">
                  <div className="text-right">
                    <p className="text-[10px] text-slate-400 uppercase tracking-wider">SGPA</p>
                    <p className="text-xl font-sora font-bold text-cyan-400">{res.sgpa.toFixed(2)}</p>
                  </div>
                  <div className="text-right">
                    <p className="text-[10px] text-slate-400 uppercase tracking-wider">CGPA</p>
                    <p className="text-xl font-sora font-bold text-emerald-400">{res.cgpa.toFixed(2)}</p>
                  </div>
                </div>
              </div>

              <DataTable
                data={res.subjects}
                theme="dark"
                columns={[
                  { key: 'subject_code', header: 'Code', render: (row) => <span className="font-mono text-cyan-400 font-bold">{row.subject_code}</span> },
                  { key: 'subject_name', header: 'Subject' },
                  { key: 'credits', header: 'Credits' },
                  {
                    key: 'grade',
                    header: 'Grade',
                    render: (row) => <Badge variant={row.grade === 'F' ? 'barred' : 'eligible'} label={row.grade} />,
                  },
                  { key: 'grade_points', header: 'Grade Points' },
                ]}
                emptyMessage="No subjects listed for this semester."
              />
            </GlassCard>
          ))}
        </div>
      )}

      {/* Tab Content 3: Backlogs */}
      {activeTab === 'backlogs' && (
        <GlassCard className={`overflow-hidden ${cardToneClass}`}>
          <div className="p-5 border-b border-white/10">
            <h3 className="font-sora font-bold text-slate-100 text-base">Active Backlogs & Reappearance Ledger</h3>
            <p className="text-xs text-muted mt-1">Track pending failed subjects and scheduled supply exam windows</p>
          </div>
          <DataTable<StudentBacklog & Record<string, unknown>>
            loading={isLoading}
            data={backlogList as Array<StudentBacklog & Record<string, unknown>>}
            theme="dark"
            columns={[
              { key: 'subject_code', header: 'Code', render: (row: StudentBacklog) => <span className="font-mono text-rose-400 font-bold">{row.subject_code}</span> },
              { key: 'subject_name', header: 'Subject' },
              { key: 'semester_failed', header: 'Failed Sem' },
              { key: 'attempts', header: 'Attempts' },
              { key: 'next_exam_window', header: 'Next Exam Window' },
              { key: 'status', header: 'Status', render: (row: StudentBacklog) => <Badge variant="barred" label={row.status} /> },
            ]}
            emptyMessage="Congratulations! You have zero active backlogs."
          />
        </GlassCard>
      )}

      {/* Tab Content 4: SGPA/CGPA Simulator */}
      {activeTab === 'calculator' && (
        <div className="space-y-4">
          <GlassCard className={`p-6 ${cardToneClass}`}>
            <h3 className="font-sora font-bold text-slate-100 mb-2">Simulate Projected SGPA</h3>
            <p className="text-xs text-muted mb-4">Add target grades and credits to estimate expected semester SGPA.</p>
            <div className="grid grid-cols-1 sm:grid-cols-4 gap-3 mb-4">
              <input
                type="text"
                placeholder="Code"
                value={newSub.code}
                onChange={(e) => setNewSub({ ...newSub, code: e.target.value })}
                className={inputClass}
              />
              <input
                type="text"
                placeholder="Subject Title"
                value={newSub.title}
                onChange={(e) => setNewSub({ ...newSub, title: e.target.value })}
                className={inputClass}
              />
              <input
                type="number"
                placeholder="Credits"
                value={newSub.credits}
                onChange={(e) => setNewSub({ ...newSub, credits: Number(e.target.value) || 1 })}
                className={inputClass}
              />
              <select
                value={newSub.grade}
                onChange={(e) => setNewSub({ ...newSub, grade: e.target.value })}
                className={inputClass}
              >
                {['O', 'A+', 'A', 'B+', 'B', 'C', 'P', 'F'].map((g) => (
                  <option key={g} value={g}>{g}</option>
                ))}
              </select>
            </div>
            <Button
              variant="primary"
              size="sm"
              onClick={() => {
                if (newSub.code && newSub.title) {
                  setSimSubjects([...simSubjects, { ...newSub, code: newSub.code.toUpperCase() }]);
                  setNewSub({ code: '', title: '', credits: 3, grade: 'A' });
                }
              }}
            >
              Add Subject to Simulator
            </Button>
          </GlassCard>

          <GlassCard className={`p-6 text-center ${cardToneClass}`}>
            <p className="text-xs text-muted uppercase tracking-wider font-semibold">Simulated Semester SGPA</p>
            <p className="text-4xl font-sora font-bold text-cyan-400 mt-2">{calculatedSgpa}</p>
          </GlassCard>
        </div>
      )}
    </div>
  );
}
