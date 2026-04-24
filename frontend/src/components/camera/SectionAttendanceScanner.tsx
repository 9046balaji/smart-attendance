import { useState, useEffect, useCallback } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import CameraCapture from './CameraCapture';
import { Camera, CheckCircle2, AlertCircle, Loader2, User } from 'lucide-react';
import toast from 'react-hot-toast';

interface SectionAttendanceScannerProps {
  sectionId: string;
  sessionId?: string;
  onAttendanceMarked?: (result: any) => void;
}

export default function SectionAttendanceScanner({
  sectionId,
  sessionId,
  onAttendanceMarked,
}: SectionAttendanceScannerProps) {
  const [showCamera, setShowCamera] = useState(false);
  const [capturedImage, setCapturedImage] = useState<string | null>(null);
  const [scanning, setScanning] = useState(false);
  const [scanResult, setScanResult] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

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
  });

  const handleCapture = useCallback(async (imageData: string) => {
    setCapturedImage(imageData);
    setScanning(true);
    setError(null);

    try {
      // Send image to backend for face recognition
      const response = await api.post(
        ENDPOINTS.SECTION_ATTENDANCE.RECOGNIZE(sectionId),
        {
          image: imageData,
          section_id: sectionId,
          session_id: sessionId ?? null,
        }
      );

      setScanResult(response.data);
      
      if (response.data.status === "marked" && response.data.matches_section) {
        toast.success(`Attendance marked for ${response.data.student_name}`);
        if (onAttendanceMarked) {
          onAttendanceMarked(response.data);
        }
      } else {
        toast.error(
          response.data.message || 
          'Student does not belong to this section'
        );
      }
    } catch (err: any) {
      console.error('Scan error:', err);
      const errorMessage = err.response?.data?.detail || 'Recognition failed. Please try again.';
      setError(errorMessage);
    } finally {
      setScanning(false);
    }
  }, [sectionId, onAttendanceMarked]);

  const handleCancelCapture = useCallback(() => {
    setShowCamera(false);
    setCapturedImage(null);
    setScanResult(null);
    setError(null);
  }, []);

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
    } catch (err) {
      console.error('Manual entry error:', err);
      setError('Failed to mark attendance. Check student ID and section.');
    } finally {
      setScanning(false);
    }
  };

  if (showCamera) {
    return (
      <CameraCapture
        onCapture={handleCapture}
        onCancel={handleCancelCapture}
        sectionId={sectionId}
        label="Section Attendance Scanner"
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
            <div className="flex items-center gap-2 rounded-full bg-cyan-600/20 px-4 py-2">
              <CheckCircle2 className="h-5 w-5 text-cyan-400" />
              <span className="text-sm font-semibold text-cyan-300">
                {loadingStudents ? 'Loading...' : `${sectionStudents?.faiss_enrolled || 0} students enrolled`}
              </span>
            </div>
          </div>
        </div>

        {/* Scanner Card */}
        <div className="rounded-2xl bg-white/5 p-6 backdrop-blur-xl border border-white/10">
          <h2 className="mb-4 text-lg font-semibold text-white">
            Attendance Scanner
          </h2>

          <div className="grid gap-4 md:grid-cols-2">
            {/* Camera Button */}
            <button
              type="button"
              onClick={() => setShowCamera(true)}
              disabled={scanning}
              className="group relative overflow-hidden rounded-xl bg-gradient-to-br from-cyan-600 to-blue-600 p-8 text-left transition-all hover:scale-105 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <div className="absolute inset-0 bg-gradient-to-br from-cyan-600/20 to-blue-600/20 opacity-0 transition-opacity group-hover:opacity-100" />
              <Camera className="mb-4 h-12 w-12 text-white" />
              <h3 className="text-xl font-bold text-white">Start Camera</h3>
              <p className="mt-2 text-sm text-cyan-100">
                Capture face from camera for automatic attendance
              </p>
            </button>

            {/* Manual Entry */}
            <div className="rounded-xl bg-white/5 p-6 border border-white/10">
              <h3 className="mb-3 text-sm font-semibold text-white">
                Manual Entry
              </h3>
              <ManualEntryForm
                onEnter={handleManualEntry}
                disabled={scanning}
              />
            </div>
          </div>

          {/* Status Display */}
          {error && (
            <div className="mt-4 flex items-center gap-3 rounded-xl bg-rose-500/10 p-4 border border-rose-500/20">
              <AlertCircle className="h-6 w-6 text-rose-400" />
              <p className="text-rose-300">{error}</p>
            </div>
          )}

          {scanResult && (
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
          )}
        </div>

        {/* Section Students List */}
        <div className="rounded-2xl bg-white/5 p-6 backdrop-blur-xl border border-white/10">
          <h2 className="mb-4 text-lg font-semibold text-white">
            Section Students ({sectionStudents?.faiss_enrolled || 0} enrolled)
          </h2>

          {loadingStudents ? (
            <div className="flex items-center justify-center py-8">
              <Loader2 className="h-8 w-8 animate-spin text-cyan-400" />
            </div>
          ) : (
            <div className="max-h-64 overflow-y-auto rounded-xl bg-white/5">
              {sectionStudents?.students && sectionStudents.students.length > 0 ? (
                <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-3 p-3">
                  {sectionStudents.students.map((student: any) => (
                    <button
                      key={student.id}
                      type="button"
                      onClick={() => handleManualEntry(student.id)}
                      disabled={scanning}
                      className="flex items-center gap-3 rounded-lg bg-white/5 p-3 text-left transition-all hover:bg-white/10 disabled:opacity-50"
                    >
                      <div className="flex h-10 w-10 items-center justify-center rounded-full bg-cyan-600/20 text-cyan-400">
                        <User className="h-5 w-5" />
                      </div>
                      <div className="min-w-0">
                        <p className="truncate text-sm font-semibold text-white">
                          {student.name}
                        </p>
                        <p className="truncate text-xs text-slate-400">
                          {student.id}
                        </p>
                      </div>
                    </button>
                  ))}
                </div>
              ) : (
                <div className="py-8 text-center text-slate-400">
                  No students found in this section
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function ManualEntryForm({ onEnter, disabled }: { onEnter: (id: string) => void; disabled: boolean }) {
  const [studentId, setStudentId] = useState('');

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    onEnter(studentId);
    setStudentId('');
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-3">
      <input
        type="text"
        value={studentId}
        onChange={(e) => setStudentId(e.target.value)}
        placeholder="Enter student ID"
        disabled={disabled}
        className="w-full rounded-lg bg-white/10 px-4 py-3 text-white placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-cyan-500 disabled:opacity-50"
      />
      <button
        type="submit"
        disabled={disabled || !studentId.trim()}
        className="w-full rounded-lg bg-cyan-600 py-3 font-semibold text-white transition-all hover:bg-cyan-700 disabled:opacity-50 disabled:cursor-not-allowed"
      >
        Mark Attendance
      </button>
    </form>
  );
}
