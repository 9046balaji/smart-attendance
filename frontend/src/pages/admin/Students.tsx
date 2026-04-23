import { ReactNode, useEffect, useMemo, useRef, useState } from 'react';
import { isAxiosError } from 'axios';
import { Camera, CheckCircle, FileSpreadsheet, UploadCloud, Users, X } from 'lucide-react';
import toast from 'react-hot-toast';
import { useEnrollFace, useImportStudents, useStudents, useStudentStats } from '@/hooks/useStudents';
import { useDebounce } from '@/hooks/useDebounce';
import type { Student } from '@/types/api';

type TabId = 'list' | 'import' | 'status';

type GuidedShot = {
  file: File;
  sharpness: number;
};

function getApiErrorMessage(error: unknown, fallback: string): string {
  if (!isAxiosError(error)) {
    return error instanceof Error ? error.message : fallback;
  }

  const data = error.response?.data;
  if (typeof data === 'string' && data.trim()) {
    return data;
  }

  if (data && typeof data === 'object') {
    if ('detail' in data) {
      const detail = (data as { detail?: unknown }).detail;
      if (typeof detail === 'string' && detail.trim()) {
        return detail;
      }
      if (Array.isArray(detail) && detail.length > 0) {
        const first = detail[0];
        if (typeof first === 'string') {
          return first;
        }
        if (first && typeof first === 'object' && 'msg' in first) {
          const msg = (first as { msg?: unknown }).msg;
          if (typeof msg === 'string') {
            return msg;
          }
        }
      }
    }

    if ('message' in data) {
      const message = (data as { message?: unknown }).message;
      if (typeof message === 'string' && message.trim()) {
        return message;
      }
    }
  }

  return fallback;
}

function FaceEnrollmentModal({ student, onClose }: { student: Student; onClose: () => void }) {
  const [mode, setMode] = useState<'file' | 'camera' | 'guided'>('file');
  const [file, setFile] = useState<File | null>(null);
  const [capturedFile, setCapturedFile] = useState<File | null>(null);
  const [guidedShots, setGuidedShots] = useState<GuidedShot[]>([]);
  const [guidedStep, setGuidedStep] = useState(0);
  const [guidedCountdown, setGuidedCountdown] = useState<number | null>(null);
  const [isGuidedAutoCapturing, setIsGuidedAutoCapturing] = useState(false);
  const [cameraError, setCameraError] = useState<string | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const guidedShotsRef = useRef<GuidedShot[]>([]);
  const guidedAutoStopRef = useRef(false);
  const enrollFace = useEnrollFace();

  const GUIDED_POSES = [
    'Look straight',
    'Turn slightly left',
    'Turn slightly right',
    'Tilt slightly up',
    'Natural smile',
  ];

  const stopCamera = () => {
    guidedAutoStopRef.current = true;
    setIsGuidedAutoCapturing(false);
    setGuidedCountdown(null);
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
  };

  useEffect(() => {
    const startCamera = async () => {
      if (mode === 'file') {
        stopCamera();
        return;
      }
      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          video: { width: { ideal: 1280 }, height: { ideal: 720 }, facingMode: 'user' },
        });
        streamRef.current = stream;
        setCameraError(null);
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
        }
      } catch {
        setCameraError('Camera access denied or unavailable.');
      }
    };

    void startCamera();
    return () => stopCamera();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode]);

  useEffect(() => {
    guidedShotsRef.current = guidedShots;
  }, [guidedShots]);

  const calculateSharpness = (context: CanvasRenderingContext2D, width: number, height: number): number => {
    if (width < 3 || height < 3) return 0;
    const rgba = context.getImageData(0, 0, width, height).data;
    const gray = new Float32Array(width * height);

    for (let i = 0, p = 0; i < rgba.length; i += 4, p += 1) {
      gray[p] = 0.299 * rgba[i] + 0.587 * rgba[i + 1] + 0.114 * rgba[i + 2];
    }

    let sum = 0;
    let sumSq = 0;
    let count = 0;
    for (let y = 1; y < height - 1; y += 1) {
      for (let x = 1; x < width - 1; x += 1) {
        const idx = y * width + x;
        const lap =
          gray[idx - width] +
          gray[idx - 1] +
          gray[idx + 1] +
          gray[idx + width] -
          4 * gray[idx];
        sum += lap;
        sumSq += lap * lap;
        count += 1;
      }
    }

    if (count === 0) return 0;
    const mean = sum / count;
    return Math.max(0, sumSq / count - mean * mean);
  };

  const captureFromCamera = (
    filename = `${student.id}_camera_enroll.jpg`
  ): { file: File; sharpness: number } | null => {
    if (!videoRef.current || !canvasRef.current) return null;
    const video = videoRef.current;
    const canvas = canvasRef.current;
    const context = canvas.getContext('2d');
    if (!context || video.videoWidth === 0 || video.videoHeight === 0) return null;

    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    context.drawImage(video, 0, 0, canvas.width, canvas.height);
    const sharpness = calculateSharpness(context, canvas.width, canvas.height);

    const dataUrl = canvas.toDataURL('image/jpeg', 0.9);
    const base64 = dataUrl.split(',')[1];
    if (!base64) return null;

    const binary = atob(base64);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i += 1) {
      bytes[i] = binary.charCodeAt(i);
    }
    return {
      file: new File([bytes], filename, { type: 'image/jpeg' }),
      sharpness,
    };
  };

  const captureGuidedShot = (showToast = true): boolean => {
    const current = guidedShotsRef.current;
    const nextIndex = current.length + 1;
    const shot = captureFromCamera(`${student.id}_guided_${nextIndex}.jpg`);
    if (!shot) {
      if (showToast) {
        toast.error('Could not capture guided photo.');
      }
      return false;
    }
    const nextShots = [...current, shot].slice(0, GUIDED_POSES.length);
    setGuidedShots(nextShots);
    setGuidedStep(Math.min(nextShots.length, GUIDED_POSES.length - 1));
    if (showToast) {
      toast.success(`Captured step ${nextShots.length}/${GUIDED_POSES.length}`);
    }
    return true;
  };

  const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

  const startGuidedAutoCapture = async () => {
    if (isGuidedAutoCapturing) return;
    if (guidedShotsRef.current.length >= GUIDED_POSES.length) {
      toast('Guided capture already complete.');
      return;
    }

    guidedAutoStopRef.current = false;
    setIsGuidedAutoCapturing(true);

    while (!guidedAutoStopRef.current && guidedShotsRef.current.length < GUIDED_POSES.length) {
      for (let c = 3; c >= 1; c -= 1) {
        if (guidedAutoStopRef.current) break;
        setGuidedCountdown(c);
        await wait(1000);
      }
      if (guidedAutoStopRef.current) break;

      const ok = captureGuidedShot(false);
      if (!ok) {
        toast.error('Auto-capture failed, please capture manually.');
        break;
      }
      setGuidedCountdown(null);
      await wait(250);
    }

    setGuidedCountdown(null);
    setIsGuidedAutoCapturing(false);
    guidedAutoStopRef.current = false;
  };

  const submit = () => {
    const bestGuided =
      guidedShots.length > 0
        ? guidedShots.reduce((best, current) =>
            current.sharpness > best.sharpness ? current : best
          )
        : null;

    const successMessage =
      mode === 'guided' && bestGuided
        ? `Face enrolled successfully (guided: ${guidedShots.length} shots, selected sharpness ${bestGuided.sharpness.toFixed(0)})`
        : 'Face enrolled successfully';

    const selected =
      mode === 'camera'
        ? capturedFile
        : mode === 'guided'
          ? bestGuided?.file ?? null
          : file;
    if (!selected) {
      if (mode === 'guided') {
        toast.error('Please complete at least one guided capture.');
      } else {
        toast.error(mode === 'camera' ? 'Please capture a photo first.' : 'Please select an image.');
      }
      return;
    }

    enrollFace.mutate(
      { studentId: student.id, imageFile: selected },
      {
        onSuccess: () => {
          toast.success(successMessage);
          stopCamera();
          onClose();
        },
        onError: (error) => {
          toast.error(getApiErrorMessage(error, 'Failed to enroll face.'));
        },
      }
    );
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
      <div className="w-full max-w-md rounded-2xl border border-white/10 bg-[#0d1530] p-6">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h2 className="text-lg font-semibold text-white">Enroll Face</h2>
            <p className="text-sm text-slate-400">{student.name} ({student.id})</p>
          </div>
          <button
            onClick={() => {
              stopCamera();
              onClose();
            }}
            className="text-slate-400 hover:text-white"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="mb-4 grid grid-cols-3 gap-2 rounded-lg border border-white/10 bg-black/10 p-1">
          <button
            type="button"
            onClick={() => {
              setMode('file');
              setCapturedFile(null);
              guidedAutoStopRef.current = true;
              setGuidedCountdown(null);
            }}
            className={`rounded-md px-3 py-2 text-sm ${mode === 'file' ? 'bg-cyan-500 text-slate-900 font-semibold' : 'text-slate-300'}`}
          >
            Upload File
          </button>
          <button
            type="button"
            onClick={() => {
              setMode('camera');
              setGuidedShots([]);
              setGuidedStep(0);
              guidedAutoStopRef.current = true;
              setGuidedCountdown(null);
            }}
            className={`rounded-md px-3 py-2 text-sm ${mode === 'camera' ? 'bg-cyan-500 text-slate-900 font-semibold' : 'text-slate-300'}`}
          >
            Use Camera
          </button>
          <button
            type="button"
            onClick={() => {
              setMode('guided');
              setCapturedFile(null);
              setGuidedShots([]);
              setGuidedStep(0);
              guidedAutoStopRef.current = true;
              setGuidedCountdown(null);
            }}
            className={`rounded-md px-3 py-2 text-sm ${mode === 'guided' ? 'bg-cyan-500 text-slate-900 font-semibold' : 'text-slate-300'}`}
          >
            Guided
          </button>
        </div>

        {mode === 'file' ? (
          <input
            type="file"
            accept="image/jpeg,image/png,image/webp"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            className="w-full text-sm"
          />
        ) : (
          <div className="space-y-3">
            <div className="overflow-hidden rounded-lg border border-white/10 bg-black">
              <video ref={videoRef} autoPlay playsInline muted className="w-full max-h-64 object-cover" />
              <canvas ref={canvasRef} className="hidden" />
            </div>
            {cameraError ? <p className="text-sm text-red-300">{cameraError}</p> : null}
            {mode === 'camera' ? (
              <>
                <button
                  type="button"
                  onClick={() => {
                    const shot = captureFromCamera();
                    if (!shot) {
                      toast.error('Could not capture image from camera.');
                      return;
                    }
                    setCapturedFile(shot.file);
                    toast.success('Photo captured.');
                  }}
                  className="inline-flex items-center rounded-lg border border-cyan-500/30 bg-cyan-500/10 px-3 py-2 text-sm text-cyan-300"
                >
                  <Camera className="mr-2 h-4 w-4" />
                  Capture Photo
                </button>
                <p className="text-xs text-slate-400">
                  {capturedFile ? `Captured: ${capturedFile.name}` : 'No photo captured yet.'}
                </p>
              </>
            ) : (
              <>
                <div className="rounded-lg border border-white/10 bg-white/5 p-3">
                  <p className="text-sm text-slate-200">
                    Step {Math.min(guidedShots.length + 1, GUIDED_POSES.length)}/{GUIDED_POSES.length}: {GUIDED_POSES[Math.min(guidedStep, GUIDED_POSES.length - 1)]}
                  </p>
                  <p className="mt-1 text-xs text-slate-400">
                    Capture each pose for better enrollment quality. Enrollment uses the sharpest guided frame.
                  </p>
                </div>
                {guidedCountdown !== null ? (
                  <div className="rounded-lg border border-cyan-400/40 bg-cyan-500/10 p-3 text-center text-cyan-200">
                    Auto-capturing in {guidedCountdown}...
                  </div>
                ) : null}
                <button
                  type="button"
                  onClick={captureGuidedShot}
                  disabled={guidedShots.length >= GUIDED_POSES.length || isGuidedAutoCapturing}
                  className="inline-flex items-center rounded-lg border border-cyan-500/30 bg-cyan-500/10 px-3 py-2 text-sm text-cyan-300 disabled:opacity-50"
                >
                  <Camera className="mr-2 h-4 w-4" />
                  Capture Guided Shot
                </button>
                <button
                  type="button"
                  onClick={() => {
                    if (isGuidedAutoCapturing) {
                      guidedAutoStopRef.current = true;
                      setIsGuidedAutoCapturing(false);
                      setGuidedCountdown(null);
                      return;
                    }
                    void startGuidedAutoCapture();
                  }}
                  disabled={guidedShots.length >= GUIDED_POSES.length}
                  className="inline-flex items-center rounded-lg border border-violet-500/30 bg-violet-500/10 px-3 py-2 text-sm text-violet-300 disabled:opacity-50"
                >
                  {isGuidedAutoCapturing ? 'Stop Auto Capture' : 'Start Auto Capture'}
                </button>
                <div className="text-xs text-slate-400">
                  Captured {guidedShots.length}/{GUIDED_POSES.length}
                  {guidedShots.length > 0
                    ? ` • best sharpness: ${Math.max(...guidedShots.map((shot) => shot.sharpness)).toFixed(0)}`
                    : ''}
                </div>
              </>
            )}
          </div>
        )}

        <div className="mt-6 flex justify-end gap-3">
          <button
            onClick={() => {
              stopCamera();
              onClose();
            }}
            className="px-4 py-2 rounded-lg bg-white/10 text-slate-300"
          >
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

        {enrollFace.isPending && (
          <div className="mt-4">
            <div className="h-2 w-full overflow-hidden rounded-full bg-white/10 border border-white/10">
              <div
                className="h-full bg-cyan-400 transition-all duration-200"
                style={{ width: `${enrollFace.uploadProgress}%` }}
              />
            </div>
            <p className="mt-2 text-xs text-slate-400">Upload progress: {enrollFace.uploadProgress}%</p>
          </div>
        )}
      </div>
    </div>
  );
}

export default function Students() {
  const [activeTab, setActiveTab] = useState<TabId>('list');
  const [search, setSearch] = useState('');
  const [department, setDepartment] = useState('');
  const [year, setYear] = useState('');
  const [section, setSection] = useState('');
  const [page, setPage] = useState(1);
  const [perPage, setPerPage] = useState(25);
  const [selectedStudent, setSelectedStudent] = useState<Student | null>(null);
  const [importFile, setImportFile] = useState<File | null>(null);

  const debouncedSearch = useDebounce(search, 300);
  const queryFilters = useMemo(
    () => ({
      page,
      per_page: perPage,
      search: debouncedSearch || undefined,
      department: department || undefined,
      year: year ? Number(year) : undefined,
      section: section || undefined,
    }),
    [page, perPage, debouncedSearch, department, year, section]
  );

  const { data: studentsPage, isLoading, isError } = useStudents(queryFilters);
  const { data: stats } = useStudentStats();
  const importStudents = useImportStudents();

  const students = useMemo(() => studentsPage?.items ?? [], [studentsPage?.items]);
  const totalPages = studentsPage?.total_pages ?? 1;

  const statCards = useMemo(() => {
    if (stats) {
      return {
        total: stats.total,
        faceEnrolled: stats.face_enrolled,
        pendingEnrollment: stats.pending_enrollment,
      };
    }
    const total = students.length;
    const faceEnrolled = students.filter((student) => student.face_enrolled).length;
    return { total, faceEnrolled, pendingEnrollment: Math.max(total - faceEnrolled, 0) };
  }, [stats, students]);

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
      toast.error(getApiErrorMessage(error, 'Import failed.'));
    }
  };

  const handleSearchChange = (value: string) => {
    setSearch(value);
    setPage(1);
  };

  const tabs: Array<{ id: TabId; label: string; icon: ReactNode }> = [
    { id: 'list', label: 'Student List', icon: <Users className="w-4 h-4" /> },
    { id: 'import', label: 'Import Students', icon: <UploadCloud className="w-4 h-4" /> },
    { id: 'status', label: 'Enrollment Status', icon: <Camera className="w-4 h-4" /> },
  ];

  return (
    <div className="min-h-screen bg-white text-black p-6">
      <div className="mb-8">
        <h1 className="text-3xl font-semibold font-sora mb-6 text-black">Student Management</h1>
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
              <p className="text-2xl font-bold mt-1">{statCards.total}</p>
            </div>
            <div className="rounded-xl border border-white/10 bg-white/5 p-4">
              <p className="text-sm text-slate-400">Face Enrolled</p>
              <p className="text-2xl font-bold text-emerald-400 mt-1">{statCards.faceEnrolled}</p>
            </div>
            <div className="rounded-xl border border-white/10 bg-white/5 p-4">
              <p className="text-sm text-slate-400">Pending Enrollment</p>
              <p className="text-2xl font-bold text-amber-300 mt-1">{statCards.pendingEnrollment}</p>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
            <input
              value={search}
              onChange={(e) => handleSearchChange(e.target.value)}
              placeholder="Search student by ID/name"
              className="w-full bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-4 py-2"
            />
            <input
              value={department}
              onChange={(e) => {
                setDepartment(e.target.value);
                setPage(1);
              }}
              placeholder="Department"
              className="w-full bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-4 py-2"
            />
            <input
              value={year}
              onChange={(e) => {
                setYear(e.target.value.replace(/[^0-9]/g, ''));
                setPage(1);
              }}
              placeholder="Year"
              className="w-full bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-4 py-2"
            />
            <input
              value={section}
              onChange={(e) => {
                setSection(e.target.value.toUpperCase());
                setPage(1);
              }}
              placeholder="Section"
              className="w-full bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-4 py-2"
            />
          </div>

          {isLoading && <p className="text-slate-400">Loading students...</p>}
          {isError && <p className="text-red-300">Failed to load students.</p>}

          {!isLoading && (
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

          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="text-sm text-slate-400">
              Page {studentsPage?.page ?? page} of {totalPages}
              {studentsPage ? ` - ${studentsPage.total} total students` : ''}
            </div>
            <div className="flex items-center gap-2">
              <select
                value={perPage}
                onChange={(e) => {
                  setPerPage(Number(e.target.value));
                  setPage(1);
                }}
                className="bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2 text-sm"
              >
                <option value={10}>10 / page</option>
                <option value={25}>25 / page</option>
                <option value={50}>50 / page</option>
                <option value={100}>100 / page</option>
              </select>
              <button
                onClick={() => setPage((prev) => Math.max(1, prev - 1))}
                disabled={page <= 1 || isLoading}
                className="px-3 py-2 rounded-lg border border-white/10 bg-white/5 disabled:opacity-50"
              >
                Previous
              </button>
              <button
                onClick={() => setPage((prev) => Math.min(totalPages, prev + 1))}
                disabled={page >= totalPages || isLoading}
                className="px-3 py-2 rounded-lg border border-white/10 bg-white/5 disabled:opacity-50"
              >
                Next
              </button>
            </div>
          </div>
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
              style={{ width: `${statCards.total ? Math.round((statCards.faceEnrolled / statCards.total) * 100) : 0}%` }}
            />
          </div>
          <p className="text-sm text-slate-300 mt-2">
            {statCards.faceEnrolled}/{statCards.total} enrolled ({statCards.total ? Math.round((statCards.faceEnrolled / statCards.total) * 100) : 0}%)
          </p>
        </div>
      )}

      {selectedStudent && <FaceEnrollmentModal student={selectedStudent} onClose={() => setSelectedStudent(null)} />}
    </div>
  );
}
