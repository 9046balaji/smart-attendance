import { useState, useEffect, useCallback, useRef } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import CameraCapture from './CameraCapture';
import { Camera, CheckCircle2, AlertCircle, Loader2, User, RefreshCw, XCircle, MapPin, MapPinOff, Upload } from 'lucide-react';
import toast from 'react-hot-toast';
import {
  isWithinCampusPolygon,
  isWithinCampusFallback,
  distanceToNearestCampusAnchor,
  GEOFENCE_RADIUS_METERS,
} from '@/utils/geofence';

interface ScanResultItem {
  status: string;
  student_name?: string;
  studentName?: string;
  name?: string;
  student_section?: string;
  confidence?: number;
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
}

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
  const [error, setError] = useState<string | null>(null);
  const [uploadingImage, setUploadingImage] = useState(false);
  const [uploadProgress, setUploadProgress] = useState<string>('');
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

  // Check location on mount
  useEffect(() => {
    checkGeolocation();
  }, [checkGeolocation]);

  // Cleanup all scheduled timers on unmount
  useEffect(() => {
    const currentTimers = timerRef.current;
    return () => { currentTimers.forEach(clearTimeout); };
  }, []);

  // Helper: schedule a state reset and track it for cleanup
  const scheduleReset = useCallback((ms: number, fn: () => void) => {
    const id = setTimeout(fn, ms);
    timerRef.current.push(id);
  }, []);

  // A camera click first re-verifies location, then opens camera
  const handleStartCamera = useCallback(() => {
    if (geoStatus === 'allowed' && geoCoords) {
      setShowCamera(true);
      return;
    }
    // Re-check location before proceeding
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

  // Get section students for validation
  const { data: sectionStudents, isLoading: loadingStudents } = useQuery({
    queryKey: ['section-students', sectionId],
    queryFn: async () => {
      const response = await api.get(
        ENDPOINTS.SECTION_ENROLLMENT.LIST(sectionId)
      );
      return response.data;
    },
    enabled: !!sectionId,
    staleTime: 5 * 60 * 1000, // 5 minutes — enrollment list changes rarely during a session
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
          toast.success(`Attendance marked for ${result.student_name}`);
        }
        
        if (onAttendanceMarked) {
          onAttendanceMarked(result);
        }
      } else if (result.status === "wrong_section") {
         toast.error(result.message || 'Student belongs to another section');
      } else {
        toast.error(result.message || 'No matching students found');
      }

      // Auto-reset the result after 4 seconds to allow for continuous scanning
      scheduleReset(4000, () => {
        setScanResult(null);
      });

    } catch (err) {
      console.error('Scan error:', err);
      const errorMessage = (err as { response?: { data?: { detail?: string } } }).response?.data?.detail || 'Recognition failed. Please try again.';
      setError(errorMessage);
      
      scheduleReset(3000, () => {
        setError(null);
      });
    } finally {
      setScanning(false);
    }
  }, [sectionId, sessionId, onAttendanceMarked, geoCoords, scheduleReset]);

  const handleCancelCapture = useCallback(() => {
    setShowCamera(false);
    setScanResult(null);
    setError(null);
  }, []);

  // ── Image Upload Handler for Group Photo Recognition ─────────────────────
  const handleImageUpload = useCallback(async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;

    // Validate file type
    if (!file.type.startsWith('image/')) {
      toast.error('Please select an image file');
      return;
    }

    // Validate file size (max 10MB)
    if (file.size > 10 * 1024 * 1024) {
      toast.error('Image size must be less than 10MB');
      return;
    }

    // Geofence gate: upload path must also pass location check
    if (geoStatus !== 'allowed') {
      toast.error(
        geoStatus === 'out_of_range'
          ? `You are off campus (${geoDistance ? Math.round(geoDistance) + 'm' : 'unknown distance'}). Move on campus to mark attendance.`
          : geoStatus === 'denied'
          ? 'Location permission required for attendance marking.'
          : 'Verifying your location. Please wait.'
      );
      return;
    }

    setUploadingImage(true);
    setUploadProgress('Reading image file...');
    setError(null);
    setScanResult(null);

    try {
      // Convert image to base64
      const reader = new FileReader();
      reader.onload = async (e) => {
        const imageData = e.target?.result as string;
        
        try {
          setUploadProgress('Uploading to server...');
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
          setUploadProgress(`Processing ${result.scan_count || 0} detected faces...`);
          
          if (result.status === "marked" || result.marked_count > 0) {
            const count = result.marked_count || 0;
            if (count > 1) {
              toast.success(`Attendance marked for ${count} students!`);
            } else if (result.student_name) {
              toast.success(`Attendance marked for ${result.student_name}`);
            } else {
              toast.success('Attendance marked successfully!');
            }
            
            if (onAttendanceMarked) {
              onAttendanceMarked(result);
            }
          } else if (result.status === "wrong_section") {
            toast.error(result.message || 'Student belongs to another section');
          } else if (result.status === "no_face") {
            toast.error('No face detected in the image');
          } else if (result.status === "not_recognized") {
            toast.error(result.message || 'No matching students found');
          } else {
            toast.error(result.message || 'Recognition failed. Please try again.');
          }

          // Auto-reset the result after 6 seconds to allow for continuous scanning
          scheduleReset(6000, () => {
            setScanResult(null);
          });

        } catch (err) {
          console.error('Scan error:', err);
          const errorMessage = (err as { response?: { data?: { detail?: string } } }).response?.data?.detail || 'Recognition failed. Please try again.';
          setError(errorMessage);
          
          scheduleReset(3000, () => {
            setError(null);
          });
        } finally {
          setUploadingImage(false);
          setUploadProgress('');
        }
      };
      
      reader.onerror = () => {
        toast.error('Failed to read image file');
        setUploadingImage(false);
        setUploadProgress('');
      };
      
      reader.readAsDataURL(file);
      
    } catch (err) {
      console.error('Image upload error:', err);
      toast.error('Failed to process image');
      setUploadingImage(false);
      setUploadProgress('');
    }
  }, [sectionId, sessionId, onAttendanceMarked, geoCoords, scheduleReset, geoStatus, geoDistance]);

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
      // Signal ManualEntryForm to clear only on success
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
          } as any);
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
      } catch (err) {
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
        onCancel={handleCancelCapture}
        sectionId={sectionId}
        label="Attendance Scanner"
        isProcessing={scanning}
        result={feedbackResult}
      />
    );
  }


  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-900 via-slate-800 to-slate-900 p-4 md:p-8">
      <div className="mx-auto max-w-4xl space-y-6">
        {/* Header */}
        <div className="rounded-2xl bg-white/10 p-6 backdrop-blur-xl border border-white/10">
          <div className="flex items-center justify-between">
            <div>
              <h1 className="text-2xl font-bold text-white">
                Section Attendance Scanner
              </h1>
              <p className="text-slate-300">
                Section: <span className="text-cyan-400 font-semibold">{sectionId}</span>
              </p>
            </div>
            <div className="flex flex-col items-end gap-3">
              <div className="flex items-center gap-3">
                <div className="flex items-center gap-2 rounded-full bg-cyan-600/20 px-4 py-2">
                  <CheckCircle2 className="h-5 w-5 text-cyan-400" />
                  <span className="text-sm font-semibold text-cyan-300">
                    {loadingStudents ? 'Loading...' : `${sectionStudents?.students?.length || 0} students`}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => syncMutation.mutate()}
                  disabled={syncMutation.isPending}
                  title="Rebuild FAISS section index from master"
                  className="flex items-center gap-2 rounded-full bg-slate-600/40 px-4 py-2 text-sm text-slate-300 hover:bg-slate-50/10 disabled:opacity-50 transition-colors"
                >
                  <RefreshCw className={`h-4 w-4 ${syncMutation.isPending ? 'animate-spin' : ''}`} />
                  {syncMutation.isPending ? 'Syncing…' : 'Sync Index'}
                </button>
                <button
                  type="button"
                  onClick={() => setOfflineMode(prev => !prev)}
                  className={`flex items-center gap-2 rounded-full px-4 py-2 text-sm font-semibold transition-colors ${
                    offlineMode
                      ? 'bg-rose-600 text-white hover:bg-rose-700'
                      : 'bg-slate-600/40 text-slate-300 hover:bg-slate-50/10'
                  }`}
                >
                  <XCircle className="h-4 w-4" />
                  {offlineMode ? 'Exit Offline' : 'Offline Fallback'}
                </button>
              </div>
              {/* Geolocation status badge */}
              <div
                className={`flex items-center gap-2 rounded-full px-4 py-2 text-sm font-semibold ${
                  geoStatus === 'allowed'
                    ? 'bg-emerald-600/20 text-emerald-300'
                    : geoStatus === 'checking' || geoStatus === 'idle'
                    ? 'bg-yellow-600/20 text-yellow-300'
                    : 'bg-rose-600/20 text-rose-300'
                }`}
              >
                {geoStatus === 'allowed' ? (
                  <><MapPin className="h-4 w-4" /> On campus</>
                ) : geoStatus === 'checking' || geoStatus === 'idle' ? (
                  <><Loader2 className="h-4 w-4 animate-spin" /> Locating…</>
                ) : geoStatus === 'out_of_range' ? (
                  <><MapPinOff className="h-4 w-4" /> Off campus{geoDistance ? ` – ${Math.round(geoDistance)} m` : ''}</>
                ) : geoStatus === 'denied' ? (
                  <><MapPinOff className="h-4 w-4" /> Location denied</>
                ) : (
                  <><MapPinOff className="h-4 w-4" /> Location unavailable</>
                )}
              </div>
            </div>
          </div>
        </div>

        {/* Scanner Card */}
        <div className="rounded-2xl bg-white/5 p-6 backdrop-blur-xl border border-white/10">
          <h2 className="mb-4 text-lg font-semibold text-white">
            {offlineMode ? 'Offline Attendance Roster' : 'Attendance Scanner'}
          </h2>

          {offlineMode ? (
            <div className="space-y-4">
              <p className="text-slate-300 text-sm">
                Mark students present by selecting them from the checklist below.
                {!sessionId && (
                  <span className="text-amber-400 block mt-1">
                    ⚠️ No active session. Submitting will download a signed attendance roster JSON file.
                  </span>
                )}
              </p>
              <div className="flex flex-wrap gap-3">
                <button
                  type="button"
                  onClick={handleSubmitOfflineChecklist}
                  disabled={Object.values(selectedStudentIds).filter(Boolean).length === 0 || scanning}
                  className="rounded-xl bg-gradient-to-r from-emerald-500 to-teal-500 px-6 py-3 font-semibold text-white transition-all hover:scale-[1.02] hover:shadow-lg disabled:opacity-50 disabled:cursor-not-allowed"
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
                  className="rounded-xl bg-slate-700/50 px-4 py-3 text-sm text-slate-300 hover:bg-slate-700 transition-colors"
                >
                  Select All
                </button>
                <button
                  type="button"
                  onClick={() => setSelectedStudentIds({})}
                  className="rounded-xl bg-slate-700/50 px-4 py-3 text-sm text-slate-300 hover:bg-slate-700 transition-colors"
                >
                  Clear Selection
                </button>
              </div>
            </div>
          ) : (
            <div className="grid gap-4 md:grid-cols-3">
              {/* Camera Button */}
              <button
                type="button"
                onClick={handleStartCamera}
                disabled={scanning || geoStatus === 'checking' || uploadingImage}
                className="group relative overflow-hidden rounded-2xl bg-gradient-to-br from-cyan-600 to-blue-600 p-6 text-left transition-all hover:scale-[1.02] hover:shadow-xl hover:shadow-cyan-500/20 disabled:opacity-50 disabled:cursor-not-allowed"
              >
                <div className="absolute inset-0 bg-gradient-to-br from-cyan-600/20 to-blue-600/20 opacity-0 transition-opacity group-hover:opacity-100" />
                <div className="relative">
                  <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-white/20 backdrop-blur-sm">
                    {geoStatus === 'checking' ? (
                      <Loader2 className="h-7 w-7 text-white animate-spin" />
                    ) : geoStatus === 'out_of_range' || geoStatus === 'denied' || geoStatus === 'unavailable' ? (
                      <MapPinOff className="h-7 w-7 text-rose-300" />
                    ) : (
                      <Camera className="h-7 w-7 text-white" />
                    )}
                  </div>
                  <h3 className="text-lg font-bold text-white">Start Camera</h3>
                  <p className="mt-1.5 text-sm text-cyan-100 leading-relaxed">
                    {geoStatus === 'checking'
                      ? 'Verifying location…'
                      : geoStatus === 'out_of_range'
                      ? `Outside campus (${geoDistance ? Math.round(geoDistance) + ' m away' : 'unknown'})`
                      : geoStatus === 'denied'
                      ? 'Location permission denied'
                      : geoStatus === 'unavailable'
                      ? 'Geolocation not available'
                      : 'Capture face from camera for automatic attendance'}
                  </p>
                </div>
              </button>

              {/* Upload Image Button */}
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                disabled={scanning || uploadingImage || geoStatus !== 'allowed'}
                aria-label="Upload a group photo for attendance recognition"
                className="group relative overflow-hidden rounded-2xl bg-gradient-to-br from-violet-600 to-purple-600 p-6 text-left transition-all hover:scale-[1.02] hover:shadow-xl hover:shadow-violet-500/20 disabled:opacity-50 disabled:cursor-not-allowed"
              >
                <div className="absolute inset-0 bg-gradient-to-br from-violet-600/20 to-purple-600/20 opacity-0 transition-opacity group-hover:opacity-100" />
                <div className="relative">
                  <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-white/20 backdrop-blur-sm">
                    {uploadingImage ? (
                      <Loader2 className="h-7 w-7 text-white animate-spin" />
                    ) : (
                      <Upload className="h-7 w-7 text-white" />
                    )}
                  </div>
                  <h3 className="text-lg font-bold text-white">Upload Photo</h3>
                  <p className="mt-1.5 text-sm text-violet-100 leading-relaxed">
                    {uploadingImage
                      ? (uploadProgress || 'Processing...')
                      : 'Upload a group photo to mark attendance for multiple students'}
                  </p>
                </div>
              </button>

              {/* Hidden file input */}
              <input
                ref={fileInputRef}
                type="file"
                accept="image/*"
                onChange={handleImageUpload}
                className="hidden"
                aria-label="Select image file for attendance recognition"
              />

              {/* Manual Entry */}
              <div className="rounded-2xl bg-white/5 p-6 border border-white/10">
                <div className="flex items-center gap-2 mb-4">
                  <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-amber-500/20">
                    <User className="h-5 w-5 text-amber-400" />
                  </div>
                  <h3 className="text-lg font-semibold text-white">
                    Manual Entry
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

          {/* Status Display */}
          {error && (
            <div className="mt-4 flex items-center gap-3 rounded-xl bg-rose-500/10 p-4 border border-rose-500/20">
              <AlertCircle className="h-6 w-6 text-rose-400" />
              <p className="text-rose-300">{error}</p>
            </div>
          )}

          {scanResult && scanResult.status === 'wrong_section' ? (
            <div className="mt-4 rounded-xl bg-amber-500/10 p-6 border border-amber-500/20">
              <div className="flex items-center gap-3">
                <XCircle className="h-8 w-8 text-amber-400" />
                <div>
                  <h3 className="text-lg font-bold text-amber-300">Wrong Section</h3>
                  <p className="text-amber-200">
                    Student: <span className="font-semibold">{scanResult.student_name}</span>
                  </p>
                  <p className="text-sm text-amber-400">
                    Enrolled in: {scanResult.student_section}
                  </p>
                  <p className="text-sm text-amber-400">Attendance NOT marked.</p>
                </div>
              </div>
            </div>
          ) : scanResult && ((scanResult.marked_count ?? 0) > 1 || (scanResult.results && scanResult.results.length > 1)) ? (
            // Multiple students recognized (from group photo upload)
            <div className="mt-4 rounded-xl bg-emerald-500/10 p-6 border border-emerald-500/20">
              <div className="flex items-center gap-3 mb-4">
                <CheckCircle2 className="h-8 w-8 text-emerald-400" />
                <div>
                  <h3 className="text-lg font-bold text-emerald-300">
                    Group Attendance Marked
                  </h3>
                  <p className="text-sm text-emerald-400">
                    {scanResult.marked_count || 0} students marked present
                  </p>
                </div>
              </div>
              {/* Summary counts grid */}
              <div className="grid grid-cols-3 gap-2 mb-3">
                <div className="rounded-lg bg-emerald-500/20 border border-emerald-500/20 p-2 text-center">
                  <p className="text-xl font-bold text-emerald-400">{scanResult.marked_count || 0}</p>
                  <p className="text-xs text-emerald-300">Marked</p>
                </div>
                <div className="rounded-lg bg-amber-500/20 border border-amber-500/20 p-2 text-center">
                  <p className="text-xl font-bold text-amber-400">
                    {(scanResult.results || []).filter((r) => r.status === 'wrong_section').length}
                  </p>
                  <p className="text-xs text-amber-300">Other Section</p>
                </div>
                <div className="rounded-lg bg-slate-500/20 border border-slate-500/20 p-2 text-center">
                  <p className="text-xl font-bold text-slate-400">
                    {(scanResult.results || []).filter((r) =>
                      r.status === 'not_recognized' || r.status === 'low_confidence').length}
                  </p>
                  <p className="text-xs text-slate-300">Unrecognized</p>
                </div>
              </div>
              {/* List of recognized students */}
              {scanResult.results && scanResult.results.length > 0 && (
                <div className="max-h-48 overflow-y-auto space-y-2">
                  {scanResult.results.filter((r) => r.status === 'marked').map((r, i: number) => (
                    <div key={i} className="flex items-center justify-between bg-emerald-500/20 border border-emerald-500/30 rounded-lg py-2 px-4">
                      <span className="text-white font-medium">{r.student_name || r.studentName || r.name}</span>
                      {r.confidence && (
                        <span className="text-xs text-emerald-300">
                          {(r.confidence * 100).toFixed(0)}%
                        </span>
                      )}
                    </div>
                  ))}
                </div>
              )}
              {/* Wrong-section students — detected but NOT marked */}
              {scanResult.results && scanResult.results.filter((r) => r.status === 'wrong_section').length > 0 && (
                <div className="mt-3 border-t border-amber-500/30 pt-3">
                  <p className="text-xs font-semibold text-amber-400 mb-2 uppercase tracking-wide">
                    Detected from other sections — NOT marked:
                  </p>
                  <div className="space-y-1.5">
                    {scanResult.results
                      .filter((r) => r.status === 'wrong_section')
                      .map((r, i: number) => (
                        <div key={i} className="flex items-center justify-between rounded-lg bg-amber-500/10 border border-amber-500/20 py-1.5 px-3">
                          <span className="text-amber-200 text-sm font-medium">
                            {r.student_name || r.studentName}
                          </span>
                          <span className="text-amber-400 text-xs font-mono">
                            {r.student_section}
                          </span>
                        </div>
                      ))}
                  </div>
                </div>
              )}
            </div>
          ) : scanResult ? (
            <div className="mt-4 rounded-xl bg-emerald-500/10 p-6 border border-emerald-500/20">
              <div className="flex items-center gap-3">
                <CheckCircle2 className="h-8 w-8 text-emerald-400" />
                <div>
                  <h3 className="text-lg font-bold text-emerald-300">
                    Attendance Verified
                  </h3>
                  <p className="text-emerald-200">
                    Student: <span className="font-semibold">{scanResult.student_name}</span>
                  </p>
                  <p className="text-sm text-emerald-400">
                    Section: {scanResult.student_section}
                  </p>
                  {scanResult.confidence && (
                    <p className="text-sm text-emerald-400">
                      Confidence: {(scanResult.confidence * 100).toFixed(1)}%
                    </p>
                  )}
                </div>
              </div>
            </div>
          ) : null}
        </div>

        {/* Section Students List */}
        <div className="rounded-2xl bg-white/5 p-6 backdrop-blur-xl border border-white/10">
          <h2 className="mb-4 text-lg font-semibold text-white">
            Section Students ({sectionStudents?.students?.length || 0} enrolled)
          </h2>

          {loadingStudents ? (
            <div className="flex items-center justify-center py-8">
              <Loader2 className="h-8 w-8 animate-spin text-cyan-400" />
            </div>
          ) : (
            <div className="max-h-96 overflow-y-auto rounded-xl bg-white/5">
              {sectionStudents?.students && sectionStudents.students.length > 0 ? (
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 p-3">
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
                            // Auto-dismiss the pending state after 3 seconds
                            scheduleReset(3000, () => setPendingManualStudentId((prev) => prev === student.id ? null : prev));
                          }
                        }
                      }}
                      disabled={scanning && !offlineMode}
                      aria-label={offlineMode ? `Toggle attendance selection for ${student.name}` : `Mark attendance for ${student.name} (${student.id})`}
                      className={`flex items-center gap-3 rounded-lg p-3 text-left transition-all hover:scale-[1.02] disabled:opacity-50 border ${
                        offlineMode
                          ? selectedStudentIds[student.id]
                            ? 'bg-emerald-500/20 border-emerald-500/40 hover:bg-emerald-500/30'
                            : 'bg-white/5 border-white/5 hover:bg-white/10 hover:border-emerald-500/30'
                          : pendingManualStudentId === student.id
                          ? 'bg-amber-500/20 border-amber-500/40 hover:bg-amber-500/30'
                          : 'bg-white/5 border-white/5 hover:bg-white/10 hover:border-cyan-500/30'
                      }`}
                    >
                      {offlineMode ? (
                        <input
                          type="checkbox"
                          checked={!!selectedStudentIds[student.id]}
                          onChange={() => {}}
                          className="h-5 w-5 shrink-0 rounded border-white/20 bg-white/5 text-emerald-600 focus:ring-emerald-500 focus:ring-offset-slate-900"
                        />
                      ) : (
                        <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-cyan-500/30 to-blue-500/30 text-cyan-300 font-bold">
                          {student.name?.charAt(0).toUpperCase() || 'S'}
                        </div>
                      )}
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-sm font-semibold text-white">
                          {student.name}
                        </p>
                        <p className="truncate text-xs text-slate-400 font-mono">
                          {student.id}
                        </p>
                        {!offlineMode && pendingManualStudentId === student.id && (
                          <p className="text-xs text-amber-400 font-semibold mt-0.5">Tap again to confirm</p>
                        )}
                      </div>
                    </button>
                  ))}
                </div>
              ) : (
                <div className="py-12 text-center">
                  <User className="mx-auto h-12 w-12 text-slate-600 mb-3" />
                  <p className="text-slate-400">No students found in this section</p>
                  <p className="text-sm text-slate-500 mt-1">Sync the index to load students</p>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function ManualEntryForm({ onEnter, disabled }: { onEnter: (id: string) => Promise<boolean>; disabled: boolean }) {
  const [studentId, setStudentId] = useState('');

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const success = await onEnter(studentId);
    // Only clear the input on success — user can retry on failure
    if (success) {
      setStudentId('');
    }
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-3">
      <div className="relative">
        <input
          type="text"
          value={studentId}
          onChange={(e) => setStudentId(e.target.value)}
          placeholder="Enter student ID"
          disabled={disabled}
          aria-label="Student ID for manual attendance entry"
          className="w-full rounded-xl bg-white/10 border border-white/10 px-4 py-3 text-white placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-cyan-500 focus:border-transparent transition-all disabled:opacity-50"
        />
      </div>
      <button
        type="submit"
        disabled={disabled || !studentId.trim()}
        className="w-full rounded-xl bg-gradient-to-r from-amber-500 to-orange-500 py-3 font-semibold text-white transition-all hover:from-amber-600 hover:to-orange-600 hover:shadow-lg disabled:opacity-50 disabled:cursor-not-allowed"
      >
        Mark Attendance
      </button>
    </form>
  );
}
