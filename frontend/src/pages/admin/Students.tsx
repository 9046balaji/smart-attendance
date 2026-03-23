import { ReactNode, useMemo, useState } from 'react';
import { Camera, CheckCircle, FileSpreadsheet, UploadCloud, Users, X } from 'lucide-react';
import toast from 'react-hot-toast';
import { useEnrollFace, useImportStudents, useStudents, useStudentStats } from '@/hooks/useStudents';
import type { Student } from '@/types/api';

type TabId = 'list' | 'import' | 'status';

function normalizeStudents(data: unknown): Student[] {
  if (Array.isArray(data)) return data as Student[];
  if (data && typeof data === 'object' && 'items' in data) {
    return (((data as { items?: unknown[] }).items ?? []) as Student[]) ?? [];
  }
  return [];
}

function FaceEnrollmentModal({ student, onClose }: { student: Student; onClose: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const enrollFace = useEnrollFace(student.id);

  const submit = async () => {
    if (!file) {
      toast.error('Please select an image.');
      return;
    }

    const formData = new FormData();
    formData.append('file', file);

    try {
      await enrollFace.mutateAsync(formData);
      toast.success(`Face enrolled for ${student.name}.`);
      onClose();
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Failed to enroll face.';
      toast.error(message);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
      <div className="w-full max-w-md rounded-2xl border border-white/10 bg-[#0d1530] p-6">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h2 className="text-lg font-semibold text-white">Enroll Face</h2>
            <p className="text-sm text-slate-400">{student.name} ({student.id})</p>
          </div>
          <button onClick={onClose} className="text-slate-400 hover:text-white">
            <X className="w-5 h-5" />
          </button>
        </div>

        <input
          type="file"
          accept="image/jpeg,image/png,image/webp"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          className="w-full text-sm"
        />

        <div className="mt-6 flex justify-end gap-3">
          <button onClick={onClose} className="px-4 py-2 rounded-lg bg-white/10 text-slate-300">
            Cancel
          </button>
          <button
            onClick={submit}
            disabled={enrollFace.isPending}
            className="px-4 py-2 rounded-lg bg-cyan-500 text-slate-900 font-semibold disabled:opacity-60"
          >
            {enrollFace.isPending ? 'Uploading...' : 'Enroll'}
          </button>
        </div>
      </div>
    </div>
  );
}

export default function Students() {
  const [activeTab, setActiveTab] = useState<TabId>('list');
  const [search, setSearch] = useState('');
  const [selectedStudent, setSelectedStudent] = useState<Student | null>(null);
  const [importFile, setImportFile] = useState<File | null>(null);

  const studentsQuery = useStudents({ page: 1, per_page: 100, search: search || undefined });
  const statsQuery = useStudentStats();
  const importStudents = useImportStudents();

  const students = useMemo(() => normalizeStudents(studentsQuery.data), [studentsQuery.data]);

  const stats = useMemo(() => {
    const apiStats = statsQuery.data as unknown;
    if (apiStats && typeof apiStats === 'object') {
      const s = apiStats as Partial<{
        total: number;
        face_enrolled: number;
        pending_enrollment: number;
      }>;
      if (typeof s.total === 'number') {
        return {
          total: s.total,
          faceEnrolled: s.face_enrolled ?? 0,
          pendingEnrollment: s.pending_enrollment ?? 0,
        };
      }
    }

    const total = students.length;
    const faceEnrolled = students.filter((student) => student.face_enrolled).length;
    return {
      total,
      faceEnrolled,
      pendingEnrollment: total - faceEnrolled,
    };
  }, [statsQuery.data, students]);

  const handleImport = async () => {
    if (!importFile) {
      toast.error('Please choose a CSV/XLSX file to import.');
      return;
    }

    const formData = new FormData();
    formData.append('file', importFile);

    try {
      const result = await importStudents.mutateAsync(formData);
      toast.success(`Import complete: ${result.imported} imported, ${result.skipped} skipped.`);
      setImportFile(null);
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Import failed.';
      toast.error(message);
    }
  };

  const tabs: Array<{ id: TabId; label: string; icon: ReactNode }> = [
    { id: 'list', label: 'Student List', icon: <Users className="w-4 h-4" /> },
    { id: 'import', label: 'Import Students', icon: <UploadCloud className="w-4 h-4" /> },
    { id: 'status', label: 'Enrollment Status', icon: <Camera className="w-4 h-4" /> },
  ];

  return (
    <div className="min-h-screen bg-[#0a0f1e] text-white p-6">
      <div className="mb-8">
        <h1 className="text-3xl font-semibold font-sora mb-6">Student Management</h1>
        <div className="flex gap-2 border-b border-white/10">
          {tabs.map((tab) => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={`flex items-center gap-2 px-4 py-3 text-sm ${
                activeTab === tab.id ? 'text-cyan-300 border-b-2 border-cyan-300' : 'text-slate-400'
              }`}
            >
              {tab.icon}
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      {activeTab === 'list' && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div className="rounded-xl border border-white/10 bg-white/5 p-4">
              <p className="text-sm text-slate-400">Total Students</p>
              <p className="text-2xl font-bold mt-1">{stats.total}</p>
            </div>
            <div className="rounded-xl border border-white/10 bg-white/5 p-4">
              <p className="text-sm text-slate-400">Face Enrolled</p>
              <p className="text-2xl font-bold text-emerald-400 mt-1">{stats.faceEnrolled}</p>
            </div>
            <div className="rounded-xl border border-white/10 bg-white/5 p-4">
              <p className="text-sm text-slate-400">Pending Enrollment</p>
              <p className="text-2xl font-bold text-amber-300 mt-1">{stats.pendingEnrollment}</p>
            </div>
          </div>

          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search student by ID/name"
            className="w-full md:w-96 bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-4 py-2"
          />

          {studentsQuery.isLoading && <p className="text-slate-400">Loading students...</p>}
          {studentsQuery.error && <p className="text-red-300">Failed to load students.</p>}

          {!studentsQuery.isLoading && (
            <div className="overflow-x-auto rounded-2xl border border-white/10 bg-white/5">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-white/10 text-slate-400">
                    <th className="p-3 text-left">Student</th>
                    <th className="p-3 text-left">Department</th>
                    <th className="p-3 text-left">Year/Section</th>
                    <th className="p-3 text-left">Face</th>
                    <th className="p-3 text-right">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {students.map((student) => (
                    <tr key={student.id} className="border-b border-white/5">
                      <td className="p-3">
                        <div className="font-medium">{student.name}</div>
                        <div className="text-xs text-slate-500">{student.roll_number ?? student.id}</div>
                      </td>
                      <td className="p-3">{student.department}</td>
                      <td className="p-3">
                        Y{student.year} / {student.section}
                      </td>
                      <td className="p-3">
                        {student.face_enrolled ? (
                          <span className="inline-flex items-center text-emerald-300 text-xs">
                            <CheckCircle className="w-3 h-3 mr-1" /> Enrolled
                          </span>
                        ) : (
                          <span className="text-amber-300 text-xs">Pending</span>
                        )}
                      </td>
                      <td className="p-3 text-right">
                        <button
                          onClick={() => setSelectedStudent(student)}
                          className="px-3 py-1.5 rounded-lg border border-cyan-500/30 bg-cyan-500/10 text-cyan-300"
                        >
                          {student.face_enrolled ? 'Re-enroll' : 'Enroll Face'}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {activeTab === 'import' && (
        <div className="rounded-2xl border border-white/10 bg-white/5 p-6 max-w-2xl">
          <div className="flex items-center gap-2 mb-4">
            <FileSpreadsheet className="w-5 h-5 text-cyan-300" />
            <h2 className="text-lg font-semibold">Bulk Import Students</h2>
          </div>
          <input
            type="file"
            accept=".csv,.xlsx"
            onChange={(e) => setImportFile(e.target.files?.[0] ?? null)}
            className="w-full mb-4"
          />
          <button
            onClick={handleImport}
            disabled={importStudents.isPending}
            className="px-4 py-2 rounded-lg bg-violet-500 text-white font-semibold disabled:opacity-60"
          >
            {importStudents.isPending ? 'Importing...' : 'Import'}
          </button>
        </div>
      )}

      {activeTab === 'status' && (
        <div className="rounded-2xl border border-white/10 bg-white/5 p-6 max-w-2xl">
          <h2 className="text-lg font-semibold mb-4">Enrollment Status</h2>
          <p className="text-sm text-slate-400 mb-3">Live counts from students API</p>
          <div className="w-full h-3 bg-[#111827] rounded-full overflow-hidden border border-white/10">
            <div
              className="h-full bg-gradient-to-r from-cyan-400 to-violet-500"
              style={{ width: `${stats.total ? Math.round((stats.faceEnrolled / stats.total) * 100) : 0}%` }}
            />
          </div>
          <p className="text-sm text-slate-300 mt-2">
            {stats.faceEnrolled}/{stats.total} enrolled ({stats.total ? Math.round((stats.faceEnrolled / stats.total) * 100) : 0}%)
          </p>
        </div>
      )}

      {selectedStudent && <FaceEnrollmentModal student={selectedStudent} onClose={() => setSelectedStudent(null)} />}
    </div>
  );
}
