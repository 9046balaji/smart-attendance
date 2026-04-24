import { useState, useMemo } from 'react';
import GlassCard from '@/components/ui/GlassCard';
import DataTable from '@/components/ui/DataTable';
import { Button } from '@/components/ui/Button';
import type { LastYearSubject } from '../types';
import { GRADE_POINTS } from '../types';

interface AcademicsSectionProps {
  cgpa: number;
  setCgpa: (value: number) => void;
  lastYearSubjects: LastYearSubject[];
  setLastYearSubjects: React.Dispatch<React.SetStateAction<LastYearSubject[]>>;
  cardToneClass: string;
  inputClass: string;
  removeActionClass: string;
}

export function AcademicsSection({
  cgpa,
  setCgpa,
  lastYearSubjects,
  setLastYearSubjects,
  cardToneClass,
  inputClass,
  removeActionClass,
}: AcademicsSectionProps) {
  const [newSubject, setNewSubject] = useState<LastYearSubject>({
    code: '',
    title: '',
    credits: 3,
    grade: 'A',
  });

  const calculatedSgpa = useMemo(() => {
    if (!lastYearSubjects.length) return 0;
    const totalCredits = lastYearSubjects.reduce((sum, item) => sum + item.credits, 0);
    if (!totalCredits) return 0;
    const weightedPoints = lastYearSubjects.reduce((sum, item) => {
      const gradePoint = GRADE_POINTS[item.grade.toUpperCase()] ?? 0;
      return sum + gradePoint * item.credits;
    }, 0);
    return Number((weightedPoints / totalCredits).toFixed(2));
  }, [lastYearSubjects]);

  const handleAddSubject = () => {
    if (!newSubject.code.trim() || !newSubject.title.trim()) return;
    setLastYearSubjects((prev) => [
      ...prev,
      {
        code: newSubject.code.trim().toUpperCase(),
        title: newSubject.title.trim(),
        credits: Math.max(1, newSubject.credits),
        grade: newSubject.grade.toUpperCase(),
      },
    ]);
    setNewSubject({ code: '', title: '', credits: 3, grade: 'A' });
  };

  const handleRemoveSubject = (code: string) => {
    setLastYearSubjects((prev) => prev.filter((row) => row.code !== code));
  };

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <GlassCard className={`p-4 ${cardToneClass}`}>
          <p className="text-sm text-muted">Current CGPA</p>
          <input
            type="number"
            min={0}
            max={10}
            step={0.01}
            value={cgpa}
            onChange={(event) => setCgpa(Number(event.target.value) || 0)}
            className={`mt-2 w-full ${inputClass}`}
          />
        </GlassCard>
        <GlassCard className={`p-4 ${cardToneClass}`}>
          <p className="text-sm text-muted">Last Year SGPA (Calculated)</p>
          <p className="mt-3 text-2xl font-sora font-semibold text-primary">{calculatedSgpa}</p>
        </GlassCard>
        <GlassCard className={`p-4 ${cardToneClass}`}>
          <p className="text-sm text-muted">Subjects Added</p>
          <p className="mt-3 text-2xl font-sora font-semibold text-primary">{lastYearSubjects.length}</p>
        </GlassCard>
      </div>

      <GlassCard className={`p-4 ${cardToneClass}`}>
        <h3 className="font-sora font-semibold text-primary mb-3">Add Last Year Subject Details</h3>
        <div className="grid grid-cols-1 md:grid-cols-5 gap-3">
          <input
            type="text"
            placeholder="Code"
            value={newSubject.code}
            onChange={(event) => setNewSubject((prev) => ({ ...prev, code: event.target.value }))}
            className={inputClass}
          />
          <input
            type="text"
            placeholder="Subject title"
            value={newSubject.title}
            onChange={(event) => setNewSubject((prev) => ({ ...prev, title: event.target.value }))}
            className={`${inputClass} md:col-span-2`}
          />
          <input
            type="number"
            min={1}
            max={10}
            value={newSubject.credits}
            onChange={(event) => setNewSubject((prev) => ({ ...prev, credits: Number(event.target.value) || 1 }))}
            className={inputClass}
          />
          <select
            value={newSubject.grade}
            onChange={(event) => setNewSubject((prev) => ({ ...prev, grade: event.target.value }))}
            className={inputClass}
          >
            {Object.keys(GRADE_POINTS).map((grade) => (
              <option key={grade} value={grade}>
                {grade}
              </option>
            ))}
          </select>
        </div>
        <div className="mt-3">
          <Button type="button" onClick={handleAddSubject}>
            Add Subject
          </Button>
        </div>
      </GlassCard>

      <DataTable<LastYearSubject & Record<string, unknown>>
        data={lastYearSubjects as Array<LastYearSubject & Record<string, unknown>>}
        theme="dark"
        columns={[
          { key: 'code', header: 'Code' },
          { key: 'title', header: 'Subject' },
          { key: 'credits', header: 'Credits' },
          { key: 'grade', header: 'Grade' },
          {
            key: 'action',
            header: 'Action',
            render: (row: LastYearSubject) => (
              <button
                type="button"
                onClick={() => handleRemoveSubject(row.code)}
                className={removeActionClass}
              >
                Remove
              </button>
            ),
          },
        ]}
        emptyMessage="No last year subjects added yet."
      />
    </div>
  );
}
