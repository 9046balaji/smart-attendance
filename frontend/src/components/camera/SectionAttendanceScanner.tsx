import { useState, useEffect, useCallback, useRef } from 'react';
import { ScanSequence, type DetectedFace } from '@/components/camera/ScanSequence';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import CameraCapture from './CameraCapture';
import { Camera, CheckCircle2, AlertCircle, Loader2, User, RefreshCw, XCircle, MapPin, MapPinOff, Upload } from 'lucide-react';
import toast from 'react-hot-toast';
import { extractErrorDetail } from '@/utils/apiError';
import {
  isWithinCampusPolygon,
  isWithinCampusFallback,
  distanceToNearestCampusAnchor,
  GEOFENCE_RADIUS_METERS,
} from '@/utils/geofence';
import GlassCard from '@/components/ui/GlassCard';
import PageHeader from '@/components/ui/PageHeader';

interface ScanResultItem {
  status: string;
  /** [x, y, w, h] in source-image pixels. Null when the detector gave no box. */
  bbox?: [number, number, number, number] | null;
  face_index?: number;
  /** Which photo of the batch this face came from. */
  photo_index?: number;
  student_name?: string;
  studentName?: string;
  name?: string;
  student_section?: string;
  confidence?: number;
}

/** One student's verdict for the whole batch, not one face. */
interface StudentVerdict {
  student_id: string;
  student_name: string;
  confidence: number;
  status: string;
  seen_in_photos?: number[];
  student_section?: string;
  message?: string;
}

interface PhotoSummary {
  photo_index: number;
  faces_detected: number;
  error?: string;
}

export interface AttendanceScanResult {
  status: 'error' | 'marked' | 'wrong_section' | 'success' | 'low_confidence' | 'not_recognized' | 'no_face';
  message?: string;
  student_name?: string;
  student_section?: string;
  confidence?: number;
  marked_count?: number;
  scan_count?: number;
  results?: ScanResultItem[];
  // Batch aggregates. Optional because the same component still renders
  // responses from the single-image path and from older deployments.
  photos_processed?: number;
  total_faces_detected?: number;
  wrong_section_count?: number;
  unknown_count?: number;
  photos?: PhotoSummary[];
  marked?: StudentVerdict[];
  wrong_section?: StudentVerdict[];
  errors?: string[];
}

/** Max photos per scan — mirrors MAX_IMAGES_PER_REQUEST on the server. */
const MAX_BATCH_PHOTOS = 12;

interface SectionAttendanceScannerProps {
  sectionId: string;
  sessionId?: string;
  onAttendanceMarked?: (result: AttendanceScanResult) => void;
}

export default function SectionAttendanceScanner({
  sectionId,
  sessionId,
  onAttendanceMarked,
}: SectionAttendanceScannerProps) {
  const [showCamera, setShowCamera] = useState(false);
  const [scanning, setScanning] = useState(false);
  const [scanResult, setScanResult] = useState<AttendanceScanResult | null>(null);
  // T5.6 — the frame that produced the current result, kept so ScanSequence can
  // draw the server's boxes over the actual photo. Cleared with the result.
  const [capturedFrame, setCapturedFrame] = useState<
    { src: string; width: number; height: number } | null
  >(null);
  const [error, setError] = useState<string | null>(null);
  const [uploadingImage, setUploadingImage] = useState(false);
  const [uploadProgress, setUploadProgress] = useState<string>('');
  /** Object URLs for the current batch's thumbnails. Revoked on replace. */
  const [previews, setPreviews] = useState<string[]>([]);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const timerRef = useRef<ReturnType<typeof setTimeout>[]>([]);
  const [pendingManualStudentId, setPendingManualStudentId] = useState<string | null>(null);
  const [offlineMode, setOfflineMode] = useState(false);
  const [selectedStudentIds, setSelectedStudentIds] = useState<Record<string, boolean>>({});

  // Geolocation state
  type GeoStatus = 'idle' | 'checking' | 'allowed' | 'denied' | 'out_of_range' | 'unavailable';
  const [geoStatus, setGeoStatus] = useState<GeoStatus>('idle');
  const [geoCoords, setGeoCoords] = useState<{ lat: number; lon: number } | null>(null);
  const [geoDistance, setGeoDistance] = useState<number | null>(null);

  // ── Geolocation check ────────────────────────────────────────────────────
  const checkGeolocation = useCallback(() => {
    if (!navigator.geolocation) {
      setGeoStatus('unavailable');
      return;
    }
    setGeoStatus('checking');
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const { latitude: lat, longitude: lon } = pos.coords;
        const dist = distanceToNearestCampusAnchor(lat, lon);
        setGeoCoords({ lat, lon });
        setGeoDistance(dist);
        if (isWithinCampusPolygon(lat, lon) || isWithinCampusFallback(lat, lon)) {
          setGeoStatus('allowed');
        } else {
          setGeoStatus('out_of_range');
        }
      },
      (err) => {
        console.warn('Geolocation error:', err);
        setGeoStatus(err.code === err.PERMISSION_DENIED ? 'denied' : 'unavailable');
      },
      { enableHighAccuracy: true, timeout: 10_000, maximumAge: 30_000 },
    );
  }, []);

  useEffect(() => {
    checkGeolocation();
  }, [checkGeolocation]);

  useEffect(() => {
    const currentTimers = timerRef.current;
    return () => { currentTimers.forEach(clearTimeout); };
  }, []);

  // Release the last batch's object URLs when the scanner unmounts. Navigating
  // away mid-scan would otherwise leave them pinned for the page's lifetime.
  const previewsRef = useRef<string[]>([]);
  previewsRef.current = previews;
  useEffect(() => () => { previewsRef.current.forEach(URL.revokeObjectURL); }, []);

  const scheduleReset = useCallback((ms: number, fn: () => void) => {
    const id = setTimeout(fn, ms);
    timerRef.current.push(id);
  }, []);

  const handleStartCamera = useCallback(() => {
    if (geoStatus === 'allowed' && geoCoords) {
      setShowCamera(true);
      return;
    }
    if (!navigator.geolocation) {
      setGeoStatus('unavailable');
      return;
    }
    setGeoStatus('checking');
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const { latitude: lat, longitude: lon } = pos.coords;
        const dist = distanceToNearestCampusAnchor(lat, lon);
        setGeoCoords({ lat, lon });
        setGeoDistance(dist);
        if (isWithinCampusPolygon(lat, lon) || isWithinCampusFallback(lat, lon)) {
          setGeoStatus('allowed');
          setShowCamera(true);
        } else {
          setGeoStatus('out_of_range');
          toast.error(`You are ${Math.round(dist)} m from campus. Must be within ${GEOFENCE_RADIUS_METERS} m.`);
        }
      },
      (err) => {
        console.warn('Geolocation error on camera start:', err);
        setGeoStatus(err.code === err.PERMISSION_DENIED ? 'denied' : 'unavailable');
      },
      { enableHighAccuracy: true, timeout: 10_000, maximumAge: 0 },
    );
  }, [geoStatus, geoCoords]);

  const { data: sectionStudents, isLoading: loadingStudents } = useQuery({
    queryKey: ['section-students', sectionId],
    queryFn: async () => {
      const response = await api.get(
        ENDPOINTS.SECTION_ENROLLMENT.LIST(sectionId)
      );
      return response.data;
    },
    enabled: !!sectionId,
    staleTime: 5 * 60 * 1000,
  });

  const queryClient = useQueryClient();

  const syncMutation = useMutation({
    mutationFn: async () => {
      const response = await api.post(ENDPOINTS.SECTION_ENROLLMENT.SYNC_INDEX(sectionId));
      return response.data;
    },
    onSuccess: (data) => {
      toast.success(`Index synced: ${data.students_indexed} students ready for ${sectionId}`);
      queryClient.invalidateQueries({ queryKey: ['section-students', sectionId] });
    },
    onError: () => {
      toast.error('Failed to sync section index. Please try again.');
    },
  });

  const handleCapture = useCallback(async (imageData: string) => {
    setScanning(true);
    setError(null);
    setScanResult(null);

    // Measure the frame once, here: the server's boxes are in source-image
    // pixels, so the overlay needs the natural size to scale them. Failing to
    // decode is not fatal — the scan still runs, we just skip the overlay.
    try {
      const size = await new Promise<{ width: number; height: number }>((resolve, reject) => {
        const probe = new Image();
        probe.onload = () => resolve({ width: probe.naturalWidth, height: probe.naturalHeight });
        probe.onerror = reject;
        probe.src = imageData;
      });
      setCapturedFrame({ src: imageData, ...size });
    } catch {
      setCapturedFrame(null);
    }

    try {
      const response = await api.post(
        ENDPOINTS.SECTION_ATTENDANCE.RECOGNIZE(sectionId),
        {
          image: imageData,
          section_id: sectionId,
          session_id: sessionId ?? null,
          ...(geoCoords ? { latitude: geoCoords.lat, longitude: geoCoords.lon } : {}),
        }
      );

      const result = response.data;
      setScanResult(result);
      
      if (result.status === "marked") {
        if (result.marked_count > 1) {
          toast.success(`Attendance marked for ${result.marked_count} students!`);
        } else {
          toast.success(`Attendance marked for ${result.student_name || 'Student'}`);
        }
        
        if (onAttendanceMarked) {
          onAttendanceMarked(result);
        }
      } else if (result.status === "wrong_section") {
         toast.error(result.message || 'Student belongs to another section');
      } else {
        toast.error(result.message || 'No matching students found');
      }

      scheduleReset(4000, () => {
        setScanResult(null);
      });

    } catch (err) {
      console.error('Scan error:', err);
      const errorMessage = extractErrorDetail((err as { response?: { data?: { detail?: unknown } } }).response?.data?.detail, 'Recognition failed. Please try again.');
      setError(errorMessage);
      
      scheduleReset(3000, () => {
        setError(null);
      });
    } finally {
      setScanning(false);
    }
  }, [sectionId, sessionId, onAttendanceMarked, geoCoords, scheduleReset]);

  // Only faces the server actually located. A result without a bbox is still
  // shown in the list below — it just cannot be drawn on the photo.
  const faceOverlay: DetectedFace[] = (scanResult?.results ?? [])
    .filter((r): r is ScanResultItem & { bbox: [number, number, number, number] } => Array.isArray(r.bbox))
    .map((r, i) => ({
      id: `${r.face_index ?? i}`,
      bbox: r.bbox,
      confidence: r.confidence ?? 0,
      student_name: r.student_name ?? r.studentName ?? r.name,
    }));

  const handleCancelCapture = useCallback(() => {
    setShowCamera(false);
    setScanResult(null);
    setError(null);
  }, []);

  /** Read one File as a data URL. */
  const readAsDataUrl = (file: File): Promise<string> =>
    new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = (e) => resolve(e.target?.result as string);
      reader.onerror = () => reject(new Error(`Could not read ${file.name}`));
      reader.readAsDataURL(file);
    });

  /**
   * Send a batch of photos as ONE request.
   *
   * A classroom is not covered by a single frame — faces at the back are too
   * small to embed and the front row occludes the second. Faculty shoot several
   * angles, so the whole set has to be one scan: sending them one at a time
   * would mark the same student repeatedly, and could not tell "seen in four
   * photos" from "four different people".
   *
   * The server does the aggregation (peak confidence per identity) because only
   * it knows who each face is.
   */
  const submitBatch = useCallback(
    async (images: string[]) => {
      if (images.length === 0) return;

      if (geoStatus !== 'allowed') {
        toast.error(
          geoStatus === 'out_of_range'
            ? `You are off campus (${geoDistance ? Math.round(geoDistance) + 'm' : 'unknown distance'}). Move on campus to mark attendance.`
            : geoStatus === 'denied'
              ? 'Location permission required for attendance marking.'
              : 'Verifying your location. Please wait.',
        );
        return;
      }

      setUploadingImage(true);
      setError(null);
      setScanResult(null);
      setUploadProgress(
        images.length === 1
          ? 'Scanning photo…'
          : `Scanning ${images.length} photos…`,
      );

      try {
        const response = await api.post(
          ENDPOINTS.SECTION_ATTENDANCE.RECOGNIZE(sectionId),
          {
            images,
            section_id: sectionId,
            session_id: sessionId ?? null,
            ...(geoCoords ? { latitude: geoCoords.lat, longitude: geoCoords.lon } : {}),
          },
        );

        const result: AttendanceScanResult = response.data;
        setScanResult(result);

        const marked = result.marked_count ?? 0;
        const wrongSection = result.wrong_section_count ?? 0;

        if (marked > 0) {
          const who =
            marked === 1
              ? (result.marked?.[0]?.student_name ?? result.student_name ?? '1 student')
              : `${marked} students`;
          toast.success(`Attendance marked for ${who}`);
          // Out-of-section faces are a warning, not a failure — the scan still
          // did its job for everyone who belonged in the room.
          if (wrongSection > 0) {
            toast(
              `${wrongSection} recognised face${wrongSection === 1 ? '' : 's'} from another section — not marked`,
              { icon: '⚠️' },
            );
          }
          onAttendanceMarked?.(result);
        } else if (result.status === 'wrong_section') {
          toast.error(result.message || 'Recognised students belong to another section');
        } else if (result.status === 'no_face') {
          toast.error('No face detected');
        } else {
          toast.error(result.message || 'No matching students found');
        }

        scheduleReset(8000, () => setScanResult(null));
      } catch (err) {
        console.error('Scan error:', err);
        const errorMessage =
          (err as { response?: { data?: { detail?: string } } }).response?.data?.detail ||
          'Recognition failed. Please try again.';
        setError(errorMessage);
        scheduleReset(3000, () => setError(null));
      } finally {
        setUploadingImage(false);
        setUploadProgress('');
      }
    },
    [
      sectionId,
      sessionId,
      onAttendanceMarked,
      geoCoords,
      scheduleReset,
      geoStatus,
      geoDistance,
    ],
  );

  /**
   * Accumulate a burst, then submit the whole run as ONE scan.
   *
   * Submitting each frame separately would defeat the point: the server can
   * only keep peak confidence per student, and tell "seen in three frames" from
   * "three different people", if it sees the frames together.
   */
  const burstBuffer = useRef<string[]>([]);
  const handleBurstFrame = useCallback(
    (imageData: string, index: number, total: number) => {
      if (index === 0) burstBuffer.current = [];
      burstBuffer.current.push(imageData);
      setUploadProgress(`Captured ${index + 1} of ${total}…`);
      if (index === total - 1) {
        const frames = burstBuffer.current;
        burstBuffer.current = [];
        setShowCamera(false);
        void submitBatch(frames);
      }
    },
    [submitBatch],
  );

  const handleImageUpload = useCallback(
    async (event: React.ChangeEvent<HTMLInputElement>) => {
      const fileList = Array.from(event.target.files ?? []);
      // Clearing the input here means selecting the SAME files again still
      // fires a change event; without it a re-scan after a failure silently
      // does nothing.
      event.target.value = '';
      if (fileList.length === 0) return;

      const images = fileList.filter((f) => f.type.startsWith('image/'));
      const skippedType = fileList.length - images.length;
      const oversized = images.filter((f) => f.size > 10 * 1024 * 1024);
      const usable = images.filter((f) => f.size <= 10 * 1024 * 1024);

      if (skippedType > 0) {
        toast.error(`${skippedType} file${skippedType === 1 ? '' : 's'} skipped — not an image`);
      }
      if (oversized.length > 0) {
        toast.error(
          `${oversized.length} photo${oversized.length === 1 ? '' : 's'} skipped — over 10MB`,
        );
      }
      if (usable.length === 0) return;

      // Report the truncation rather than silently dropping photos: a teacher
      // who selected 20 needs to know only the first 12 were scanned.
      let batch = usable;
      if (batch.length > MAX_BATCH_PHOTOS) {
        toast(`Only the first ${MAX_BATCH_PHOTOS} photos will be scanned`, { icon: '⚠️' });
        batch = batch.slice(0, MAX_BATCH_PHOTOS);
      }

      setUploadingImage(true);
      setUploadProgress(`Reading ${batch.length} photo${batch.length === 1 ? '' : 's'}…`);
      // Revoke the previous batch before replacing it. Object URLs pin the
      // whole file in memory until revoked, and a teacher re-scanning a dozen
      // 8MB photos several times would otherwise leak tens of megabytes.
      setPreviews((old) => {
        old.forEach(URL.revokeObjectURL);
        return batch.map((f) => URL.createObjectURL(f));
      });

      try {
        const encoded = await Promise.all(batch.map(readAsDataUrl));
        await submitBatch(encoded);
      } catch (err) {
        console.error('Image read error:', err);
        toast.error('Failed to read one or more photos');
        setUploadingImage(false);
        setUploadProgress('');
      }
    },
    [submitBatch],
  );

  const handleManualEntry = async (studentId: string) => {
    if (!studentId.trim()) return;

    setScanning(true);
    setError(null);

    try {
      const response = await api.post(
        ENDPOINTS.SECTION_ATTENDANCE.MARK(sectionId),
        { student_id: studentId, session_id: sessionId ?? null }
      );

      toast.success(`Attendance marked for ${response.data.student_name}`);
      if (onAttendanceMarked) {
        onAttendanceMarked(response.data);
      }
      return true;
    } catch (err) {
      console.error('Manual entry error:', err);
      setError('Failed to mark attendance. Check student ID and section.');
      return false;
    } finally {
      setScanning(false);
      setPendingManualStudentId(null);
    }
  };

  const handleSubmitOfflineChecklist = async () => {
    const presentIds = Object.keys(selectedStudentIds).filter(id => selectedStudentIds[id]);
    if (presentIds.length === 0) return;

    if (sessionId) {
      setScanning(true);
      setError(null);
      try {
        const response = await api.post(
          ENDPOINTS.ATTENDANCE.MARK_BULK,
          {
            session_id: sessionId,
            present_student_ids: presentIds,
          }
        );
        toast.success(`Marked ${response.data.marked || presentIds.length} students present!`);
        if (onAttendanceMarked) {
          onAttendanceMarked({
            status: 'marked',
            marked_count: response.data.marked || presentIds.length,
          } as AttendanceScanResult);
        }
      } catch (err) {
        console.error('Bulk attendance error:', err);
        setError('Failed to mark bulk attendance. Please check connection or retry.');
        toast.error('Failed to submit checklist');
      } finally {
        setScanning(false);
      }
    } else {
      try {
        const roster = {
          section_id: sectionId,
          timestamp: new Date().toISOString(),
          present_student_ids: presentIds,
          signature: `smartclass-offline-${sectionId}-${presentIds.length}-${Date.now()}`
        };
        const blob = new Blob([JSON.stringify(roster, null, 2)], { type: 'application/json' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `offline-attendance-${sectionId}-${new Date().toISOString().split('T')[0]}.json`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
        toast.success('Roster file downloaded successfully. Upload this when network is restored!');
      } catch {
        toast.error('Failed to export roster');
      }
    }
  };

  if (showCamera) {
    const feedbackResult = scanResult ? {
      status: (scanResult.status === 'no_face' ? 'error' : scanResult.status) as 'error' | 'marked' | 'wrong_section' | 'success' | 'low_confidence' | 'not_recognized',
      message: scanResult.message,
      studentName: scanResult.student_name,
      markedCount: scanResult.marked_count,
      scanCount: scanResult.scan_count,
      results: scanResult.results
    } : error ? {
      status: 'error' as const,
      message: error
    } : null;

    return (
      <CameraCapture
        onCapture={handleCapture}
        onBurstFrame={handleBurstFrame}
        onCancel={handleCancelCapture}
        sectionId={sectionId}
        label="Attendance Scanner"
        isProcessing={scanning}
        result={feedbackResult}
      />
    );
  }

  return (
    <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs max-w-5xl mx-auto px-4 py-4">
      <PageHeader
        title="Edge Vision Attendance Scanner"
        subtitle={`Section: ${sectionId} • ${loadingStudents ? 'Loading...' : `${sectionStudents?.students?.length || 0} enrolled students`}`}
        actions={[
          <div key="actions" className="flex items-center gap-2 flex-wrap font-sora">
            <button
              type="button"
              onClick={() => syncMutation.mutate()}
              disabled={syncMutation.isPending}
              className="px-3.5 py-1.5 rounded-xl border border-slate-300 dark:border-white/10 bg-slate-100 dark:bg-white/5 text-slate-700 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-white/10 flex items-center gap-2 text-xs font-semibold cursor-pointer transition-all"
            >
              <RefreshCw className={`w-3.5 h-3.5 text-[#0ea5e9] ${syncMutation.isPending ? 'animate-spin' : ''}`} />
              {syncMutation.isPending ? 'Syncing...' : 'Sync FAISS Index'}
            </button>
            <button
              type="button"
              onClick={() => setOfflineMode(prev => !prev)}
              className={`px-3.5 py-1.5 rounded-xl text-xs font-semibold cursor-pointer transition-all flex items-center gap-1.5 ${
                offlineMode
                  ? 'bg-rose-500 text-white shadow-md'
                  : 'border border-slate-300 dark:border-white/10 bg-slate-100 dark:bg-white/5 text-slate-700 dark:text-slate-300'
              }`}
            >
              <XCircle className="w-3.5 h-3.5" />
              {offlineMode ? 'Exit Offline' : 'Offline Roster'}
            </button>
            <div
              className={`px-3.5 py-1.5 rounded-xl text-xs font-semibold flex items-center gap-1.5 ${
                geoStatus === 'allowed'
                  ? 'bg-emerald-500/20 text-emerald-600 dark:text-[#00E896] border border-emerald-500/30'
                  : geoStatus === 'checking' || geoStatus === 'idle'
                  ? 'bg-amber-500/20 text-amber-500 border border-amber-500/30'
                  : 'bg-rose-500/20 text-rose-500 border border-rose-500/30'
              }`}
            >
              {geoStatus === 'allowed' ? (
                <><MapPin className="w-3.5 h-3.5" /> On Campus</>
              ) : geoStatus === 'checking' || geoStatus === 'idle' ? (
                <><Loader2 className="w-3.5 h-3.5 animate-spin" /> Locating...</>
              ) : (
                <><MapPinOff className="w-3.5 h-3.5" /> Off Campus{geoDistance ? ` (${Math.round(geoDistance)}m)` : ''}</>
              )}
            </div>
          </div>
        ]}
      />

      {/* Scanner Card */}
      <GlassCard className="p-6">
        <h2 className="text-base font-sora font-bold text-slate-900 dark:text-white mb-4">
          {offlineMode ? 'Offline Attendance Checklist' : 'Biometric AI Vision Stream & Recognition'}
        </h2>

        {offlineMode ? (
          <div className="space-y-4 font-mono text-xs">
            <p className="text-slate-600 dark:text-slate-300 leading-relaxed">
              Mark students present by selecting them from the roster checklist below.
              {!sessionId && (
                <span className="text-amber-500 font-bold block mt-1">
                  ⚠️ No active session. Submitting will download a signed attendance roster JSON file.
                </span>
              )}
            </p>
            <div className="flex flex-wrap gap-3 font-sora">
              <button
                type="button"
                onClick={handleSubmitOfflineChecklist}
                disabled={Object.values(selectedStudentIds).filter(Boolean).length === 0 || scanning}
                className="rounded-xl bg-gradient-to-r from-emerald-500 to-[#0ea5e9] px-6 py-2.5 font-semibold text-xs text-white disabled:opacity-50 cursor-pointer shadow-md"
              >
                {scanning ? 'Submitting...' : sessionId ? 'Submit Checklist Attendance' : 'Download signed attendance JSON'} ({Object.values(selectedStudentIds).filter(Boolean).length} selected)
              </button>
              <button
                type="button"
                onClick={() => {
                  const all: Record<string, boolean> = {};
                  sectionStudents?.students?.forEach((s: { id: string }) => {
                    all[s.id] = true;
                  });
                  setSelectedStudentIds(all);
                }}
                className="rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 px-4 py-2.5 text-xs text-slate-700 dark:text-slate-300 font-semibold cursor-pointer"
              >
                Select All
              </button>
              <button
                type="button"
                onClick={() => setSelectedStudentIds({})}
                className="rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 px-4 py-2.5 text-xs text-slate-700 dark:text-slate-300 font-semibold cursor-pointer"
              >
                Clear Selection
              </button>
            </div>
          </div>
        ) : (
          <div className="grid gap-4 md:grid-cols-3 font-mono text-xs">
            <button
              type="button"
              onClick={handleStartCamera}
              disabled={scanning || geoStatus === 'checking' || uploadingImage}
              className="group relative overflow-hidden rounded-2xl bg-gradient-to-br from-[#6366f1] to-[#0ea5e9] p-5 text-left text-white shadow-md hover:scale-[1.02] cursor-pointer transition-all disabled:opacity-50"
            >
              <div className="relative z-10">
                <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-white/20 border border-white/20">
                  {geoStatus === 'checking' ? (
                    <Loader2 className="size-icon-section text-white animate-spin" />
                  ) : geoStatus === 'out_of_range' || geoStatus === 'denied' || geoStatus === 'unavailable' ? (
                    <MapPinOff className="size-icon-section text-rose-200" />
                  ) : (
                    <Camera className="size-icon-section text-white" />
                  )}
                </div>
                <h3 className="text-sm font-sora font-bold text-white">Live Camera Recognition</h3>
                <p className="mt-1 text-[11px] text-cyan-100 leading-relaxed font-mono">
                  {geoStatus === 'checking'
                    ? 'Verifying location…'
                    : geoStatus === 'out_of_range'
                    ? `Outside campus (${geoDistance ? Math.round(geoDistance) + ' m away' : 'unknown'})`
                    : 'Capture face video stream for real-time identification'}
                </p>
              </div>
            </button>

            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              disabled={scanning || uploadingImage || geoStatus !== 'allowed'}
              aria-label="Upload a group photo for attendance recognition"
              className="group relative overflow-hidden rounded-2xl bg-gradient-to-br from-violet-600 to-indigo-600 p-5 text-left text-white shadow-md hover:scale-[1.02] cursor-pointer transition-all disabled:opacity-50"
            >
              <div className="relative z-10">
                <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-white/20 border border-white/20">
                  {uploadingImage ? (
                    <Loader2 className="size-icon-section text-white animate-spin" />
                  ) : (
                    <Upload className="size-icon-section text-white" />
                  )}
                </div>
                <h3 className="text-sm font-sora font-bold text-white">Group Photo Upload</h3>
                <p className="mt-1 text-[11px] text-violet-100 leading-relaxed font-mono">
                  {uploadingImage
                    ? (uploadProgress || 'Processing...')
                    : 'Upload multi-student classroom group photo for automated batch detection'}
                </p>
              </div>
            </button>

            <input
              ref={fileInputRef}
              type="file"
              accept="image/*"
              multiple
              onChange={handleImageUpload}
              className="hidden"
              aria-label="Select one or more classroom photos for attendance recognition"
            />

            <div className="rounded-2xl bg-slate-100 dark:bg-white/5 p-5 border border-slate-200 dark:border-white/10">
              <div className="flex items-center gap-2 mb-3">
                <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-amber-500/20 text-amber-500 border border-amber-500/30">
                  <User className="h-4 w-4" />
                </div>
                <h3 className="text-sm font-sora font-bold text-slate-900 dark:text-white">
                  Manual Student Override
                </h3>
              </div>
              <ManualEntryForm
                onEnter={async (id) => {
                  const ok = await handleManualEntry(id);
                  return ok ?? false;
                }}
                disabled={scanning || uploadingImage}
              />
            </div>
          </div>
        )}

        {/* Batch thumbnails — shown as soon as the photos are picked, so the
            teacher can see WHAT is being scanned while it happens. */}
        {previews.length > 0 && (
          <div className="mt-4">
            <p className="mb-2 font-mono text-2xs uppercase tracking-wide text-content-3">
              {previews.length} photo{previews.length === 1 ? '' : 's'} in this scan
            </p>
            <div className="flex flex-wrap gap-2">
              {previews.map((src, i) => {
                const faces = scanResult?.photos?.find((p) => p.photo_index === i)?.faces_detected;
                return (
                  <div key={src} className="relative">
                    <img
                      src={src}
                      alt={`Scan photo ${i + 1}`}
                      className="h-16 w-16 rounded-lg border border-line object-cover"
                    />
                    {/* Per-photo face count, so a photo that contributed
                        nothing is visibly distinguishable from one that did. */}
                    {faces !== undefined && (
                      <span
                        className={`absolute -bottom-1 -right-1 rounded-full px-1.5 py-0.5 font-mono text-2xs ${
                          faces > 0
                            ? 'bg-ok-soft text-ok border border-ok-line'
                            : 'bg-attention-soft text-attention border border-attention-line'
                        }`}
                      >
                        {faces}
                      </span>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* Aggregated batch summary. Deliberately reports faces and students as
            separate numbers: one student photographed four times is four faces
            but one attendance record, and collapsing them hides both the
            recognition rate and the duplicate handling. */}
        {scanResult && (scanResult.photos_processed ?? 0) > 0 && (
          <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
            {[
              { label: 'Photos', value: scanResult.photos_processed ?? 0, tone: 'neutral' },
              { label: 'Faces found', value: scanResult.total_faces_detected ?? 0, tone: 'neutral' },
              { label: 'Marked present', value: scanResult.marked_count ?? 0, tone: 'ok' },
              { label: 'Wrong section', value: scanResult.wrong_section_count ?? 0, tone: 'warn' },
            ].map((stat) => (
              <div
                key={stat.label}
                className={`rounded-xl border p-3 ${
                  stat.tone === 'ok' && stat.value > 0
                    ? 'border-ok-line bg-ok-soft'
                    : stat.tone === 'warn' && stat.value > 0
                      ? 'border-attention-line bg-attention-soft'
                      : 'border-line bg-surface-2'
                }`}
              >
                <p className="font-data text-xl text-content">{stat.value}</p>
                <p className="font-mono text-2xs uppercase tracking-wide text-content-3">
                  {stat.label}
                </p>
              </div>
            ))}
          </div>
        )}

        {/* Out-of-section detail. These students were correctly identified and
            deliberately NOT marked — naming them is the point, otherwise the
            teacher cannot tell a protection event from a recognition failure. */}
        {scanResult?.wrong_section && scanResult.wrong_section.length > 0 && (
          <div className="mt-3 rounded-xl border border-attention-line bg-attention-soft p-3">
            <p className="mb-2 flex items-center gap-2 font-mono text-2xs uppercase tracking-wide text-attention">
              <AlertCircle className="h-3.5 w-3.5" />
              Recognised but not marked — belongs to another section
            </p>
            <ul className="space-y-1">
              {scanResult.wrong_section.map((w) => (
                <li key={w.student_id} className="flex justify-between font-mono text-xs text-content">
                  <span>{w.student_name}</span>
                  <span className="text-content-3">{w.student_section}</span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {/* Status Display */}
        {error && (
          <div className="mt-4 flex items-center gap-3 rounded-xl bg-rose-500/10 p-4 border border-rose-500/30 text-rose-500 font-mono text-xs">
            <AlertCircle className="h-5 w-5 shrink-0" />
            <p>{error}</p>
          </div>
        )}

        {scanResult && scanResult.status === 'wrong_section' ? (
          <div className="mt-4 rounded-xl bg-amber-500/10 p-5 border border-amber-500/30 font-mono text-xs">
            <div className="flex items-center gap-3">
              <XCircle className="h-7 w-7 text-amber-500 shrink-0" />
              <div>
                <h3 className="text-sm font-sora font-bold text-amber-500">Section Mismatch Detected</h3>
                <p className="text-slate-700 dark:text-slate-200 mt-0.5">
                  Student: <span className="font-bold">{scanResult.student_name}</span>
                </p>
                <p className="text-xs text-amber-500 mt-0.5">
                  Enrolled in Section: {scanResult.student_section} (NOT marked for current section)
                </p>
              </div>
            </div>
          </div>
        ) : scanResult && ((scanResult.marked_count ?? 0) > 1 || (scanResult.results && scanResult.results.length > 1)) ? (
          <div className="mt-4 rounded-xl bg-emerald-500/10 p-5 border border-emerald-500/30 font-mono text-xs">
            {/* T5.6 — the scan overlay, now that the API returns a bbox per
                detected face. Only rendered when the server actually gave
                boxes: drawing invented rectangles over a real classroom photo
                would tell a teacher "we found this person *here*" when we do
                not know that. Ring weight encodes confidence, so the faces
                needing a human decision are the ones that stay visible. */}
            {capturedFrame && faceOverlay.length > 0 && (
              <div className="relative mb-4 overflow-hidden rounded-control">
                <img
                  src={capturedFrame.src}
                  alt="Scanned classroom frame"
                  className="w-full"
                />
                <ScanSequence
                  phase="settled"
                  faces={faceOverlay}
                  frameWidth={capturedFrame.width}
                  frameHeight={capturedFrame.height}
                />
              </div>
            )}

            <div className="flex items-center gap-3 mb-4">
              <CheckCircle2 className="h-7 w-7 text-emerald-600 dark:text-[#00E896] shrink-0" />
              <div>
                <h3 className="text-sm font-sora font-bold text-emerald-600 dark:text-[#00E896]">
                  Group Photo Attendance Verified
                </h3>
                <p className="text-xs text-slate-600 dark:text-slate-300">
                  {scanResult.marked_count || 0} students marked present
                </p>
              </div>
            </div>
            
            <div className="grid grid-cols-3 gap-2 mb-3">
              <div className="rounded-xl bg-emerald-500/20 border border-emerald-500/30 p-2 text-center">
                <p className="text-lg font-bold text-emerald-600 dark:text-[#00E896] font-sora">{scanResult.marked_count || 0}</p>
                <p className="text-[10px] text-slate-500 uppercase font-bold">Marked</p>
              </div>
              <div className="rounded-xl bg-amber-500/20 border border-amber-500/30 p-2 text-center">
                <p className="text-lg font-bold text-amber-500 font-sora">
                  {(scanResult.results || []).filter((r) => r.status === 'wrong_section').length}
                </p>
                <p className="text-[10px] text-slate-500 uppercase font-bold">Other Sec</p>
              </div>
              <div className="rounded-xl bg-slate-200 dark:bg-slate-800 p-2 text-center">
                <p className="text-lg font-bold text-slate-600 dark:text-slate-400 font-sora">
                  {(scanResult.results || []).filter((r) =>
                    r.status === 'not_recognized' || r.status === 'low_confidence').length}
                </p>
                <p className="text-[10px] text-slate-500 uppercase font-bold">Unrecognized</p>
              </div>
            </div>

            {scanResult.results && scanResult.results.length > 0 && (
              <div className="max-h-48 overflow-y-auto space-y-2 pr-1">
                {scanResult.results.filter((r) => r.status === 'marked').map((r, i: number) => (
                  <div key={i} className="flex items-center justify-between bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 rounded-xl py-2 px-3">
                    <span className="font-bold text-slate-900 dark:text-white">{r.student_name || r.studentName || r.name}</span>
                    {r.confidence && (
                      <span className="text-[10px] font-bold text-emerald-600 dark:text-[#00E896]">
                        {(r.confidence * 100).toFixed(0)}% Match
                      </span>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        ) : scanResult ? (
          <div className="mt-4 rounded-xl bg-emerald-500/10 p-5 border border-emerald-500/30 font-mono text-xs">
            <div className="flex items-center gap-3">
              <CheckCircle2 className="h-7 w-7 text-emerald-600 dark:text-[#00E896] shrink-0" />
              <div>
                <h3 className="text-sm font-sora font-bold text-emerald-600 dark:text-[#00E896]">
                  Attendance Verified
                </h3>
                <p className="text-slate-900 dark:text-white font-bold mt-0.5">
                  Student: {scanResult.student_name}
                </p>
                <p className="text-xs text-slate-500">
                  Section: {scanResult.student_section}
                </p>
              </div>
            </div>
          </div>
        ) : null}
      </GlassCard>

      {/* Section Students List */}
      <GlassCard className="p-6">
        <h2 className="mb-4 text-base font-sora font-bold text-slate-900 dark:text-white">
          Enrolled Section Directory ({sectionStudents?.students?.length || 0} students)
        </h2>

        {loadingStudents ? (
          <div className="flex items-center justify-center py-12">
            <Loader2 className="size-icon-tile animate-spin text-[#0ea5e9]" />
          </div>
        ) : (
          <div className="max-h-96 overflow-y-auto rounded-xl">
            {sectionStudents?.students && sectionStudents.students.length > 0 ? (
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 p-1">
                {sectionStudents.students.map((student: { id: string; name: string }) => (
                  <button
                    key={student.id}
                    type="button"
                    onClick={() => {
                      if (offlineMode) {
                        setSelectedStudentIds(prev => ({
                          ...prev,
                          [student.id]: !prev[student.id]
                        }));
                      } else {
                        if (pendingManualStudentId === student.id) {
                          handleManualEntry(student.id);
                        } else {
                          setPendingManualStudentId(student.id);
                          scheduleReset(3000, () => setPendingManualStudentId((prev) => prev === student.id ? null : prev));
                        }
                      }
                    }}
                    disabled={scanning && !offlineMode}
                    aria-label={offlineMode ? `Toggle attendance selection for ${student.name}` : `Mark attendance for ${student.name} (${student.id})`}
                    className={`flex items-center gap-3 rounded-xl p-3 text-left transition-all cursor-pointer border ${
                      offlineMode
                        ? selectedStudentIds[student.id]
                          ? 'bg-emerald-500/20 border-emerald-500/40'
                          : 'bg-slate-100 dark:bg-white/5 border-slate-200 dark:border-white/5'
                        : pendingManualStudentId === student.id
                        ? 'bg-amber-500/20 border-amber-500/40'
                        : 'bg-slate-100 dark:bg-white/5 border-slate-200 dark:border-white/5 hover:border-[#0ea5e9]'
                    }`}
                  >
                    {offlineMode ? (
                      <input
                        type="checkbox"
                        checked={!!selectedStudentIds[student.id]}
                        onChange={() => {}}
                        className="h-4 w-4 shrink-0 rounded text-emerald-600 focus:ring-emerald-500"
                      />
                    ) : (
                      <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#6366f1]/30 to-[#0ea5e9]/30 text-[#0ea5e9] font-bold font-sora">
                        {student.name?.charAt(0).toUpperCase() || 'S'}
                      </div>
                    )}
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-xs font-bold font-sora text-slate-900 dark:text-white">
                        {student.name}
                      </p>
                      <p className="truncate text-[11px] text-slate-500 font-mono">
                        {student.id}
                      </p>
                      {!offlineMode && pendingManualStudentId === student.id && (
                        <p className="text-[10px] text-amber-500 font-bold mt-0.5">Tap again to confirm</p>
                      )}
                    </div>
                  </button>
                ))}
              </div>
            ) : (
              <div className="py-12 text-center text-slate-500 font-mono">
                <User className="mx-auto size-icon-state text-slate-400 mb-2" />
                <p>No students found in this section roster.</p>
              </div>
            )}
          </div>
        )}
      </GlassCard>
    </div>
  );
}

function ManualEntryForm({ onEnter, disabled }: { onEnter: (id: string) => Promise<boolean>; disabled: boolean }) {
  const [studentId, setStudentId] = useState('');

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const success = await onEnter(studentId);
    if (success) {
      setStudentId('');
    }
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-3 font-mono text-xs">
      <input
        type="text"
        value={studentId}
        onChange={(e) => setStudentId(e.target.value)}
        placeholder="Enter student ID"
        disabled={disabled}
        aria-label="Student ID for manual attendance entry"
        className="w-full rounded-xl bg-white dark:bg-white/5 border border-slate-300 dark:border-white/10 px-3 py-2 text-xs text-slate-900 dark:text-white placeholder-slate-400 focus:outline-none focus:border-[#0ea5e9]"
      />
      <button
        type="submit"
        disabled={disabled || !studentId.trim()}
        className="w-full rounded-xl bg-gradient-to-r from-amber-500 to-amber-600 py-2.5 font-sora font-semibold text-xs text-white cursor-pointer shadow-md disabled:opacity-50"
      >
        Mark Attendance
      </button>
    </form>
  );
}
