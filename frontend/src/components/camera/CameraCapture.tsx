import { useEffect, useRef, useState, useCallback } from 'react';
import { Camera, X, AlertCircle, CheckCircle2, Loader2 } from 'lucide-react';

interface CameraCaptureProps {
  onCapture: (imageData: string) => void;
  /**
   * Receives each burst frame with its position. Optional: when absent, burst
   * frames fall back to `onCapture`, so an existing caller that knows nothing
   * about bursts still behaves correctly rather than dropping them.
   */
  onBurstFrame?: (imageData: string, index: number, total: number) => void;
  onCancel: () => void;
  sectionId?: string;
  studentId?: string;
  label?: string;
  isProcessing?: boolean;
  result?: {
    status: 'marked' | 'success' | 'error' | 'wrong_section' | 'low_confidence' | 'not_recognized';
    message?: string;
    studentName?: string;
    markedCount?: number;
    scanCount?: number;
    results?: Array<{
      status: string;
      student_name?: string;
      studentName?: string;
      message?: string;
    }>;
  } | null;
}

// Map getUserMedia error codes to actionable messages
const cameraErrorMessages: Record<string, string> = {
  NotAllowedError: 'Camera access denied. Enable camera permission in browser settings.',
  NotReadableError: 'Camera is in use by another application.',
  OverconstrainedError: 'Camera does not support the required resolution.',
  AbortError: 'Camera access was interrupted. Please try again.',
};

export default function CameraCapture({
  onCapture,
  onBurstFrame,
  onCancel,
  sectionId,
  label = "Capture Attendance",
  isProcessing = false,
  result = null
}: CameraCaptureProps) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const [permissionGranted, setPermissionGranted] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;
    let localStream: MediaStream | null = null;

    const startCamera = async () => {
      try {
        const mediaStream = await navigator.mediaDevices.getUserMedia({
          video: {
            facingMode: 'user',
            width: { ideal: 640 },
            height: { ideal: 480 },
          },
        });

        if (mounted) {
          localStream = mediaStream;
          streamRef.current = mediaStream;
          setPermissionGranted(true);
          setError(null);

          if (videoRef.current) {
            videoRef.current.srcObject = mediaStream;
          }
        }
      } catch (err) {
        if (mounted) {
          console.error('Camera error:', err);
          const errName = (err as DOMException)?.name || '';
          setError(cameraErrorMessages[errName] || 'Unable to access camera. Please check permissions.');
          setPermissionGranted(false);
        }
      }
    };

    startCamera();

    return () => {
      mounted = false;
      localStream?.getTracks().forEach(track => track.stop());
      streamRef.current = null;
    };
  }, []);

  // Stop the camera stream when a result is displayed (saves battery/GPU)
  useEffect(() => {
    if (result && streamRef.current) {
      streamRef.current.getTracks().forEach(t => t.stop());
      streamRef.current = null;
    }
  }, [result]);

  /** Grab the current video frame as a JPEG data URL. */
  const grabFrame = useCallback((): string | null => {
    if (!videoRef.current || !canvasRef.current) return null;
    const video = videoRef.current;
    const canvas = canvasRef.current;
    const context = canvas.getContext('2d');
    if (!context) return null;
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    context.drawImage(video, 0, 0, canvas.width, canvas.height);
    return canvas.toDataURL('image/jpeg', 0.85);
  }, []);

  const captureImage = useCallback(() => {
    if (isProcessing) return;
    const imageData = grabFrame();
    if (imageData) onCapture(imageData);
  }, [onCapture, isProcessing, grabFrame]);

  /**
   * Burst mode: BURST_COUNT frames spaced BURST_INTERVAL_MS apart.
   *
   * Not the same photo N times. The gap exists so people move between frames —
   * someone blinking, looking down or occluded in one shot is usually clear in
   * the next, which is exactly what the server-side cross-photo aggregation
   * needs to work with. Too short and every frame is identical; too long and
   * the teacher is standing still holding a phone.
   *
   * Frames are handed over one at a time through the existing `onCapture`, so
   * the caller decides whether to batch them; the camera does not need to know.
   */
  const [bursting, setBursting] = useState(false);
  const [burstProgress, setBurstProgress] = useState(0);
  const BURST_COUNT = 3;
  const BURST_INTERVAL_MS = 1200;

  const captureBurst = useCallback(async () => {
    if (isProcessing || bursting) return;
    setBursting(true);
    setBurstProgress(0);
    try {
      for (let i = 0; i < BURST_COUNT; i += 1) {
        const frame = grabFrame();
        if (frame) {
          if (onBurstFrame) onBurstFrame(frame, i, BURST_COUNT);
          else onCapture(frame);
        }
        setBurstProgress(i + 1);
        if (i < BURST_COUNT - 1) {
          await new Promise((r) => setTimeout(r, BURST_INTERVAL_MS));
        }
      }
    } finally {
      setBursting(false);
      setBurstProgress(0);
    }
  }, [isProcessing, bursting, grabFrame, onCapture, onBurstFrame]);

  if (error) {
    return (
      <div className="fixed inset-0 z-[100] flex items-center justify-center bg-slate-900/90 backdrop-blur-md font-mono text-xs p-4">
        <div className="w-full max-w-md rounded-3xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-white/10 p-6 shadow-2xl text-slate-900 dark:text-white">
          <div className="flex items-center gap-3 text-rose-500">
            <div className="rounded-2xl bg-rose-500/15 p-2.5 border border-rose-500/30">
              <AlertCircle className="size-icon-section" />
            </div>
            <h3 className="text-lg font-bold font-sora">Camera Sensor Error</h3>
          </div>
          <p className="mt-4 text-slate-600 dark:text-slate-300 leading-relaxed text-xs">{error}</p>
          <button
            type="button"
            onClick={onCancel}
            className="mt-6 w-full rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] py-3 font-sora font-semibold text-xs text-white transition-all hover:scale-[1.01] cursor-pointer shadow-md"
          >
            Close Scanner
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="fixed inset-0 z-[100] flex flex-col bg-black overflow-hidden font-sans">
      <div className="absolute inset-0 z-0">
        {!permissionGranted && (
          <div className="flex h-full w-full flex-col items-center justify-center bg-slate-950">
            <div className="relative">
              <div className="absolute -inset-4 animate-pulse rounded-full bg-cyan-500/20 blur-xl" />
              <Camera className="size-icon-state text-slate-700" />
            </div>
            <p className="mt-6 text-slate-500 font-medium tracking-wide">INITIALIZING CAMERA...</p>
          </div>
        )}
        <video
          ref={videoRef}
          autoPlay
          playsInline
          muted
          className="h-full w-full object-cover transition-opacity duration-700"
          style={{ opacity: permissionGranted ? 1 : 0 }}
        />
      </div>

      <div className="relative z-10 flex h-full flex-col">
        <div className="flex items-center justify-between px-6 py-4 bg-gradient-to-b from-black/60 to-transparent">
          <div className="flex items-center gap-4">
            <div className="h-10 w-10 flex items-center justify-center rounded-2xl bg-white/10 backdrop-blur-md border border-white/20">
              <Camera className="h-5 w-5 text-cyan-400" />
            </div>
            <div>
              <h2 className="text-lg font-bold text-white leading-tight">{label}</h2>
              <p className="text-xs text-white/60 font-medium uppercase tracking-widest">
                {sectionId ? `Section: ${sectionId}` : 'Scanner active'}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onCancel}
            className="group flex h-10 w-10 items-center justify-center rounded-full bg-white/10 backdrop-blur-md border border-white/20 transition-all hover:bg-rose-500/20 hover:border-rose-500/40"
          >
            <X className="h-5 w-5 text-white transition-transform group-hover:rotate-90" />
          </button>
        </div>

        <div className="relative flex-1 flex items-center justify-center p-4">
          <div className="relative w-full h-full max-w-4xl max-h-[600px] group transition-all duration-700">
            <div className={`absolute -inset-2 rounded-[3rem] blur-3xl transition-all duration-500 ${
              isProcessing ? 'bg-cyan-500/20' :
              result?.status === 'marked' ? 'bg-emerald-500/30' :
              result?.status === 'error' || result?.status === 'wrong_section' ? 'bg-rose-500/30' : 'bg-white/5'
            }`} />

            <div className={`relative w-full h-full max-w-4xl max-h-[600px] rounded-[3rem] border-2 transition-all duration-500 flex flex-col items-center justify-center overflow-hidden ${
              isProcessing ? 'border-cyan-400 animate-pulse bg-cyan-500/5' :
              result?.status === 'marked' ? 'border-emerald-400 bg-emerald-500/10' :
              result?.status === 'error' || result?.status === 'wrong_section' ? 'border-rose-400 bg-rose-500/10' : 'border-white/30 backdrop-blur-[2px]'
            }`}>
              {isProcessing ? (
                <div className="flex flex-col items-center gap-4">
                  <div className="h-16 w-16 relative">
                    <div className="absolute inset-0 rounded-full border-4 border-cyan-500/20" />
                    <div className="absolute inset-0 rounded-full border-4 border-cyan-500 border-t-transparent animate-spin" />
                  </div>
                  <span className="text-cyan-400 font-bold text-sm tracking-widest uppercase">Analyzing Frame...</span>
                </div>
              ) : result?.status === 'marked' ? (
                <div className="flex flex-col items-center gap-6 animate-in zoom-in duration-300 w-full px-8">
                  <div className="h-20 w-20 rounded-full bg-emerald-500 flex items-center justify-center shadow-lg shadow-emerald-500/40">
                    <CheckCircle2 className="size-icon-state text-white" />
                  </div>
                  <div className="text-center w-full">
                    <span className="block text-emerald-400 font-black text-xs tracking-widest uppercase mb-2">
                      {result.markedCount && result.markedCount > 1 ? `${result.markedCount} STUDENTS MARKED` : 'VERIFIED'}
                    </span>
                    {result.results && result.results.length > 1 ? (
                      <div className="max-h-48 overflow-y-auto space-y-2 px-4 scrollbar-hide">
                        {result.results.filter((r) => r.status === 'marked').map((r, i: number) => (
                          <div key={i} className="bg-emerald-500/20 border border-emerald-500/30 rounded-xl py-2 px-4 flex items-center justify-between animate-in slide-in-from-bottom-2" style={{ animationDelay: `${i * 100}ms` }}>
                            <span className="text-white font-bold text-sm truncate">{r.student_name || r.studentName}</span>
                            <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                          </div>
                        ))}
                      </div>
                    ) : (
                      <span className="block text-white font-bold text-2xl">{result.studentName}</span>
                    )}
                  </div>
                </div>
              ) : result?.status === 'error' || result?.status === 'wrong_section' || result?.status === 'low_confidence' || result?.status === 'not_recognized' ? (
                <div className="flex flex-col items-center gap-4 animate-in zoom-in duration-300">
                  <div className="h-20 w-20 rounded-full bg-rose-500 flex items-center justify-center shadow-lg shadow-rose-500/20">
                    <AlertCircle className="size-icon-state text-white" />
                  </div>
                  <div className="text-center px-6">
                    <span className="block text-rose-400 font-black text-xs tracking-widest uppercase mb-1">{result.status.replace('_', ' ')}</span>
                    <span className="block text-white/80 font-medium text-sm leading-tight max-w-xs mx-auto">{result.message}</span>
                  </div>
                </div>
              ) : (
                <div className="flex flex-col items-center opacity-40">
                  <div className="h-1 text-white/50 w-12 rounded-full mb-2 bg-white/20 animate-pulse" />
                  <span className="text-white/50 text-[11px] font-bold tracking-[0.2em] uppercase">Full-Frame Recognition Active</span>
                </div>
              )}
              <div className="absolute top-8 left-8 h-8 w-8 border-t-4 border-l-4 border-white/20 rounded-tl-xl" />
              <div className="absolute top-8 right-8 h-8 w-8 border-t-4 border-r-4 border-white/20 rounded-tr-xl" />
              <div className="absolute bottom-8 left-8 h-8 w-8 border-b-4 border-l-4 border-white/20 rounded-bl-xl" />
              <div className="absolute bottom-8 right-8 h-8 w-8 border-b-4 border-r-4 border-white/20 rounded-br-xl" />
            </div>
          </div>
        </div>

        <div className="px-6 pb-12 pt-6 bg-gradient-to-t from-black/80 to-transparent">
          <div className="max-w-md mx-auto flex flex-col items-center gap-6">
            <div className="relative group">
              {!isProcessing && !result && (
                <>
                  <div className="absolute inset-[-8px] rounded-full border border-cyan-500/20 animate-ping" />
                  <div className="absolute inset-[-16px] rounded-full border border-cyan-500/10 animate-pulse" />
                </>
              )}
              <button
                type="button"
                onClick={captureImage}
                disabled={isProcessing || !!result || !permissionGranted}
                className={`relative flex h-20 w-20 items-center justify-center rounded-full transition-all duration-300 ${
                  isProcessing ? 'scale-90 bg-white/10' :
                  result?.status === 'success' ? 'bg-emerald-500' :
                  result?.status === 'error' || result?.status === 'wrong_section' ? 'bg-rose-500' :
                  'bg-white hover:scale-110 active:scale-95 shadow-xl shadow-cyan-500/20'
                }`}
              >
                {isProcessing ? (
                  <Loader2 className="size-icon-tile animate-spin text-white" />
                ) : result?.status === 'success' ? (
                  <CheckCircle2 className="size-icon-state text-white" />
                ) : result?.status === 'error' || result?.status === 'wrong_section' ? (
                  <AlertCircle className="size-icon-state text-white" />
                ) : (
                  <div className="h-16 w-16 rounded-full border-4 border-slate-900 border-opacity-10 flex items-center justify-center">
                    <div className="h-12 w-12 rounded-full bg-slate-900/5 group-hover:bg-slate-900/10 transition-colors" />
                  </div>
                )}
              </button>
            </div>

            {/* Burst capture. A single frame of a classroom misses whoever
                blinked or was occluded; three frames a beat apart give the
                server's cross-photo aggregation something to work with. */}
            <button
              type="button"
              onClick={captureBurst}
              disabled={isProcessing || !!result || !permissionGranted || bursting}
              className="mt-3 flex items-center gap-2 rounded-full border border-cyan-400/40 bg-cyan-500/10 px-4 py-2 font-mono text-xs text-cyan-300 transition-colors hover:bg-cyan-500/20 disabled:cursor-not-allowed disabled:opacity-40"
            >
              {bursting ? (
                <>
                  <Loader2 className="size-icon-control animate-spin" />
                  Burst {burstProgress} / {BURST_COUNT}
                </>
              ) : (
                <>
                  <Camera className="size-icon-control" />
                  Burst ×{BURST_COUNT}
                </>
              )}
            </button>

            <div className="text-center">
              <p className="text-sm font-bold text-white/90 tracking-wide uppercase">
                {isProcessing ? "Analyzing biometric data..." : result ? "Waiting to reset..." : "Tap to Capture Attendance"}
              </p>
              <p className="mt-1 text-xs text-white/40 font-medium">
                {permissionGranted ? "Face identification system active" : "Waiting for camera module..."}
              </p>
            </div>
          </div>
        </div>
      </div>
      <canvas ref={canvasRef} className="hidden" />
    </div>
  );
}