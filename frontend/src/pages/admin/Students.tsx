import { ReactNode, useEffect, useMemo, useRef, useState } from 'react';
import { isAxiosError } from 'axios';
import { Camera, CheckCircle, FileSpreadsheet, UploadCloud, Users, X } from 'lucide-react';
import toast from 'react-hot-toast';
import { useEnrollFace, useImportStudents, useStudents, useStudentStats } from '@/hooks/useStudents';
import { useDebounce } from '@/hooks/useDebounce';
import type { Student } from '@/types/api';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';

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
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4 font-mono text-xs">
      <div className="w-full max-w-md rounded-2xl border border-slate-200 dark:border-white/10 bg-white dark:bg-[#0d1424] p-6 shadow-2xl text-slate-900 dark:text-white">
        <div className="flex items-center justify-between mb-4 pb-3 border-b border-slate-200 dark:border-white/10">
          <div>
            <h2 className="text-base font-bold font-sora text-slate-900 dark:text-white">Enroll Facial Vector</h2>
            <p className="text-xs text-slate-500 mt-0.5">{student.name} ({student.id})</p>
          </div>
          <button
            onClick={() => {
              stopCamera();
              onClose();
            }}
            className="p-1 rounded-lg hover:bg-slate-100 dark:hover:bg-white/10 text-slate-500 cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="mb-4 grid grid-cols-3 gap-1 rounded-xl border border-slate-200 dark:border-white/10 bg-slate-100 dark:bg-white/5 p-1 font-sora font-semibold">
          <button
            type="button"
            onClick={() => {
              setMode('file');
              setCapturedFile(null);
              guidedAutoStopRef.current = true;
              setGuidedCountdown(null);
            }}
            className={`rounded-lg px-3 py-2 text-xs transition-all cursor-pointer ${mode === 'file' ? 'bg-[#0ea5e9] text-white shadow-xs' : 'text-slate-500 hover:text-slate-900 dark:hover:text-white'}`}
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
            className={`rounded-lg px-3 py-2 text-xs transition-all cursor-pointer ${mode === 'camera' ? 'bg-[#0ea5e9] text-white shadow-xs' : 'text-slate-500 hover:text-slate-900 dark:hover:text-white'}`}
          >
            Live Camera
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
            className={`rounded-lg px-3 py-2 text-xs transition-all cursor-pointer ${mode === 'guided' ? 'bg-[#0ea5e9] text-white shadow-xs' : 'text-slate-500 hover:text-slate-900 dark:hover:text-white'}`}
          >
            Guided 5-Pose
          </button>
        </div>

        {mode === 'file' ? (
          <input
            type="file"
            accept="image/jpeg,image/png,image/webp"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            className="w-full text-xs font-mono text-slate-700 dark:text-slate-300"
          />
        ) : (
          <div className="space-y-3">
            <div className="overflow-hidden rounded-xl border border-slate-200 dark:border-white/10 bg-slate-950">
              <video ref={videoRef} autoPlay playsInline muted className="w-full max-h-56 object-cover" />
              <canvas ref={canvasRef} className="hidden" />
            </div>
            {cameraError ? <p className="text-xs text-rose-500 font-bold">{cameraError}</p> : null}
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
                  className="inline-flex items-center rounded-xl border border-[#0ea5e9]/30 bg-[#0ea5e9]/10 px-3 py-2 text-xs font-sora font-semibold text-[#0ea5e9] cursor-pointer"
                >
                  <Camera className="mr-2 h-4 w-4" />
                  Capture Photo
                </button>
                <p className="text-[11px] text-slate-500">
                  {capturedFile ? `Captured: ${capturedFile.name}` : 'No photo captured yet.'}
                </p>
              </>
            ) : (
              <>
                <div className="rounded-xl border border-slate-200 dark:border-white/10 bg-slate-100 dark:bg-white/5 p-3">
                  <p className="text-xs font-bold font-sora text-slate-900 dark:text-white">
                    Step {Math.min(guidedShots.length + 1, GUIDED_POSES.length)}/{GUIDED_POSES.length}: {GUIDED_POSES[Math.min(guidedStep, GUIDED_POSES.length - 1)]}
                  </p>
                  <p className="mt-1 text-[11px] text-slate-500">
                    Capture each pose for higher recognition accuracy. The system selects the sharpest frame.
                  </p>
                </div>
                {guidedCountdown !== null ? (
                  <div className="rounded-xl border border-[#0ea5e9]/30 bg-[#0ea5e9]/10 p-3 text-center text-[#0ea5e9] font-bold">
                    Auto-capturing in {guidedCountdown}...
                  </div>
                ) : null}
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => captureGuidedShot()}
                    disabled={guidedShots.length >= GUIDED_POSES.length || isGuidedAutoCapturing}
                    className="inline-flex items-center rounded-xl border border-[#0ea5e9]/30 bg-[#0ea5e9]/10 px-3 py-2 text-xs font-sora font-semibold text-[#0ea5e9] cursor-pointer disabled:opacity-50"
                  >
                    <Camera className="mr-2 h-4 w-4" />
                    Capture Shot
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
                    className="inline-flex items-center rounded-xl border border-[#6366f1]/30 bg-[#6366f1]/10 px-3 py-2 text-xs font-sora font-semibold text-[#6366f1] cursor-pointer disabled:opacity-50"
                  >
                    {isGuidedAutoCapturing ? 'Stop Auto' : 'Start 5-Pose Auto'}
                  </button>
                </div>
                <div className="text-[11px] text-slate-500">
                  Captured {guidedShots.length}/{GUIDED_POSES.length}
                  {guidedShots.length > 0
                    ? ` • best sharpness: ${Math.max(...guidedShots.map((shot) => shot.sharpness)).toFixed(0)}`
                    : ''}
                </div>
              </>
            )}
          </div>
        )}

        <div className="mt-6 flex justify-end gap-3 font-sora">
          <button
            onClick={() => {
              stopCamera();
              onClose();
            }}
            className="px-4 py-2 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 text-slate-700 dark:text-slate-300 text-xs font-semibold cursor-pointer"
          >
            Cancel
          </button>
          <button
            onClick={submit}
            disabled={enrollFace.isPending}
            className="px-4 py-2 rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white font-semibold text-xs cursor-pointer shadow-md disabled:opacity-60"
          >
            {enrollFace.isPending ? 'Uploading...' : 'Enroll Vector'}
          </button>
        </div>

        {enrollFace.isPending && (
          <div className="mt-4">
            <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-white/10">
              <div
                className="h-full bg-[#0ea5e9] transition-all duration-200"
                style={{ width: `${enrollFace.uploadProgress}%` }}
              />
            </div>
            <p className="mt-2 text-[10px] text-slate-500">Upload progress: {enrollFace.uploadProgress}%</p>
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
    { id: 'list', label: 'Student Directory', icon: <Users className="w-4 h-4" /> },
    { id: 'import', label: 'Bulk Import', icon: <UploadCloud className="w-4 h-4" /> },
    { id: 'status', label: 'Enrollment Health', icon: <Camera className="w-4 h-4" /> },
  ];

  return (
    <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs">
      <PageHeader
        title="Student Registry & Biometric Vector Directory"
        subtitle="Manage student demographic records, CSV bulk provisioning, and 512-D SCRFD / AdaFace vector enrollment"
      />

      {/* ── 1. Hero Registry Banner ── */}
      <GlassCard className="py-3 px-4 sm:py-3.5 sm:px-5 relative overflow-hidden bg-gradient-to-r from-cyan-500/10 via-indigo-500/5 to-slate-100 dark:from-slate-900/90 dark:via-[#0a0f1e]/95 dark:to-slate-950/90 border border-slate-200 dark:border-white/10 shadow-md dark:shadow-xl">
        <div className="absolute -right-10 -top-10 w-36 h-36 bg-cyan-500/10 rounded-full blur-2xl pointer-events-none" />
        <div className="absolute -left-10 -bottom-10 w-36 h-36 bg-indigo-500/10 rounded-full blur-2xl pointer-events-none" />

        <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-cyan-500 to-indigo-600 p-0.5 shadow-md shadow-cyan-500/20 shrink-0">
              <div className="w-full h-full bg-white dark:bg-[#0a0f1e] rounded-[10px] flex items-center justify-center font-sora font-extrabold text-base text-cyan-600 dark:text-white">
                <Users className="w-5 h-5 text-cyan-400" />
              </div>
            </div>

            <div>
              <div className="flex flex-wrap items-center gap-1.5 mb-0.5">
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-bold bg-cyan-100 dark:bg-cyan-500/20 text-cyan-700 dark:text-cyan-400 border border-cyan-300 dark:border-cyan-500/30 flex items-center gap-1">
                  <span className="w-1.5 h-1.5 rounded-full bg-cyan-400 animate-pulse" />
                  FAISS HNSW Index Synchronized
                </span>
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-medium bg-slate-200/60 dark:bg-white/5 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-white/10 flex items-center gap-1">
                  AES-256 Vector Vault
                </span>
              </div>

              <h1 className="text-base sm:text-lg font-bold font-sora text-slate-900 dark:text-white tracking-tight leading-tight">
                Institutional Student Biometric Directory
              </h1>
              <p className="text-[11px] sm:text-xs text-slate-600 dark:text-slate-400 mt-0.5 font-mono">
                Provision campus identity records, calibrate face embedding quality scores, and synchronize edge cache vector bundles.
              </p>
            </div>
          </div>
        </div>
      </GlassCard>

      {/* ── 2. Top Metric KPI Summary Cards ── */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-6">
        <GlassCard glow="cyan" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Total Enrolled Students</span>
            <div className="p-2 rounded-xl bg-cyan-500/20 text-cyan-400"><Users className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-slate-900 dark:text-white">{statCards.total}</p>
        </GlassCard>

        <GlassCard glow="green" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Vector Enrolled</span>
            <div className="p-2 rounded-xl bg-emerald-500/20 text-emerald-400"><CheckCircle className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-emerald-600 dark:text-[#00E896]">{statCards.faceEnrolled}</p>
        </GlassCard>

        <GlassCard glow="amber" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Pending Biometrics</span>
            <div className="p-2 rounded-xl bg-amber-500/20 text-amber-400"><Camera className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-amber-500">{statCards.pendingEnrollment}</p>
        </GlassCard>

        <GlassCard glow="violet" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Enrollment Coverage</span>
            <div className="p-2 rounded-xl bg-indigo-500/20 text-indigo-400"><UploadCloud className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-indigo-400">
            {statCards.total ? Math.round((statCards.faceEnrolled / statCards.total) * 100) : 0}%
          </p>
        </GlassCard>
      </div>

      {/* ── 3. Tab Segmented Bar ── */}
      <div className="flex gap-1 bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 p-1 rounded-xl w-fit">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={`flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-sora font-semibold transition-all cursor-pointer ${
              activeTab === tab.id
                ? 'bg-slate-900 dark:bg-white text-white dark:text-slate-900 shadow-xs'
                : 'text-slate-500 hover:text-slate-900 dark:hover:text-white'
            }`}
          >
            {tab.icon}
            {tab.label}
          </button>
        ))}
      </div>

      {activeTab === 'list' && (
        <div className="space-y-6">
          <GlassCard className="p-4">
            <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
              <input
                value={search}
                onChange={(e) => handleSearchChange(e.target.value)}
                placeholder="Search student by ID/name..."
                className="w-full bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3.5 py-2 text-slate-900 dark:text-white text-xs outline-none focus:border-cyan-400 transition-colors"
              />
              <input
                value={department}
                onChange={(e) => {
                  setDepartment(e.target.value);
                  setPage(1);
                }}
                placeholder="Filter Department (e.g. CSE)"
                className="w-full bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3.5 py-2 text-slate-900 dark:text-white text-xs outline-none focus:border-cyan-400 transition-colors"
              />
              <input
                value={year}
                onChange={(e) => {
                  setYear(e.target.value.replace(/[^0-9]/g, ''));
                  setPage(1);
                }}
                placeholder="Filter Year (e.g. 2)"
                className="w-full bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3.5 py-2 text-slate-900 dark:text-white text-xs outline-none focus:border-cyan-400 transition-colors"
              />
              <input
                value={section}
                onChange={(e) => {
                  setSection(e.target.value.toUpperCase());
                  setPage(1);
                }}
                placeholder="Filter Section (e.g. A)"
                className="w-full bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3.5 py-2 text-slate-900 dark:text-white text-xs outline-none focus:border-cyan-400 transition-colors"
              />
            </div>
          </GlassCard>

          {isLoading && <p className="text-slate-500">Loading student directory...</p>}
          {isError && <p className="text-rose-500">Failed to load student directory.</p>}

          {!isLoading && (
            <GlassCard className="p-0 overflow-hidden">
              <div className="overflow-x-auto">
                <table className="w-full text-xs font-mono text-left">
                  <thead>
                    <tr className="border-b border-slate-200 dark:border-white/10 bg-slate-100 dark:bg-white/5 text-slate-500 uppercase">
                      <th className="p-3">Student Name & Roll</th>
                      <th className="p-3">Department</th>
                      <th className="p-3">Year / Section</th>
                      <th className="p-3">Vector Status</th>
                      <th className="p-3 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-white/5">
                    {students.map((student) => (
                      <tr key={student.id} className="hover:bg-slate-100/50 dark:hover:bg-white/5 transition-colors">
                        <td className="p-3">
                          <div className="font-bold font-sora text-slate-900 dark:text-white">{student.name}</div>
                          <div className="text-[11px] text-slate-500">{student.roll_number ?? student.id}</div>
                        </td>
                        <td className="p-3 text-slate-600 dark:text-slate-300 font-bold">{student.department}</td>
                        <td className="p-3 text-slate-500">
                          Y{student.year} / Sec {student.section}
                        </td>
                        <td className="p-3">
                          {student.face_enrolled ? (
                            <span className="inline-flex items-center text-emerald-600 dark:text-[#00E896] text-[10px] font-bold">
                              <CheckCircle className="w-3.5 h-3.5 mr-1" /> Vector Registered
                            </span>
                          ) : (
                            <span className="text-amber-500 text-[10px] font-bold">Pending Vector</span>
                          )}
                        </td>
                        <td className="p-3 text-right">
                          <button
                            onClick={() => setSelectedStudent(student)}
                            className="px-3.5 py-1.5 rounded-xl border border-slate-300 dark:border-white/10 bg-slate-100 dark:bg-white/5 text-xs font-sora font-semibold text-[#0ea5e9] hover:bg-slate-200 dark:hover:bg-white/10 cursor-pointer transition-colors"
                          >
                            {student.face_enrolled ? 'Re-enroll Face' : 'Enroll Face Vector'}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </GlassCard>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="text-xs text-slate-500">
              Page {studentsPage?.page ?? page} of {totalPages}
              {studentsPage ? ` • ${studentsPage.total} total students` : ''}
            </div>
            <div className="flex items-center gap-2">
              <select
                value={perPage}
                onChange={(e) => {
                  setPerPage(Number(e.target.value));
                  setPage(1);
                }}
                className="bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-1.5 text-xs text-slate-900 dark:text-white cursor-pointer"
              >
                <option value={10} className="bg-white dark:bg-slate-900">10 / page</option>
                <option value={25} className="bg-white dark:bg-slate-900">25 / page</option>
                <option value={50} className="bg-white dark:bg-slate-900">50 / page</option>
                <option value={100} className="bg-white dark:bg-slate-900">100 / page</option>
              </select>
              <button
                onClick={() => setPage((prev) => Math.max(1, prev - 1))}
                disabled={page <= 1 || isLoading}
                className="px-3 py-1.5 rounded-xl border border-slate-300 dark:border-white/10 bg-slate-100 dark:bg-white/5 text-slate-700 dark:text-slate-300 disabled:opacity-50 cursor-pointer font-sora text-xs font-semibold"
              >
                Previous
              </button>
              <button
                onClick={() => setPage((prev) => Math.min(totalPages, prev + 1))}
                disabled={page >= totalPages || isLoading}
                className="px-3 py-1.5 rounded-xl border border-slate-300 dark:border-white/10 bg-slate-100 dark:bg-white/5 text-slate-700 dark:text-slate-300 disabled:opacity-50 cursor-pointer font-sora text-xs font-semibold"
              >
                Next
              </button>
            </div>
          </div>
        </div>
      )}

      {activeTab === 'import' && (
        <GlassCard className="p-6 max-w-2xl space-y-4">
          <div className="flex items-center gap-2">
            <FileSpreadsheet className="w-5 h-5 text-[#0ea5e9]" />
            <h2 className="text-base font-bold font-sora text-slate-900 dark:text-white">Bulk Student CSV Import</h2>
          </div>
          <input
            type="file"
            accept=".csv,.xlsx"
            onChange={(e) => setImportFile(e.target.files?.[0] ?? null)}
            className="w-full text-xs font-mono text-slate-700 dark:text-slate-300"
          />
          <button
            onClick={handleImport}
            disabled={importStudents.isPending}
            className="px-4 py-2.5 rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white font-sora font-semibold text-xs disabled:opacity-60 shadow-md cursor-pointer"
          >
            {importStudents.isPending ? 'Importing Batch...' : 'Start Batch Import'}
          </button>
        </GlassCard>
      )}

      {activeTab === 'status' && (
        <GlassCard className="p-6 max-w-2xl space-y-4">
          <h2 className="text-base font-bold font-sora text-slate-900 dark:text-white">Vector Enrollment Progress</h2>
          <p className="text-xs text-slate-500">Live vector enrollment metric breakdown from students database</p>
          <div className="w-full h-3 bg-slate-100 dark:bg-white/10 rounded-full overflow-hidden border border-slate-200 dark:border-white/10">
            <div
              className="h-full bg-gradient-to-r from-[#0ea5e9] to-[#6366f1]"
              style={{ width: `${statCards.total ? Math.round((statCards.faceEnrolled / statCards.total) * 100) : 0}%` }}
            />
          </div>
          <p className="text-xs font-bold text-slate-900 dark:text-white">
            {statCards.faceEnrolled}/{statCards.total} students enrolled ({statCards.total ? Math.round((statCards.faceEnrolled / statCards.total) * 100) : 0}%)
          </p>
        </GlassCard>
      )}

      {selectedStudent ? (
        <FaceEnrollmentModal student={selectedStudent} onClose={() => setSelectedStudent(null)} />
      ) : null}
    </div>
  );
}
