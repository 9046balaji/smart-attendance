import { useEffect, useRef, useState, useCallback } from 'react';
import { Camera, X, AlertCircle, CheckCircle2, Loader2 } from 'lucide-react';

interface CameraCaptureProps {
  onCapture: (imageData: string) => void;
  onCancel: () => void;
  sectionId?: string;
  studentId?: string;
  label?: string;
}

export default function CameraCapture({
  onCapture,
  onCancel,
  sectionId,
  studentId,
  label = "Capture Your Face",
}: CameraCaptureProps) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [stream, setStream] = useState<MediaStream | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isCapturing, setIsCapturing] = useState(false);
  const [permissionGranted, setPermissionGranted] = useState(false);

  useEffect(() => {
    let mounted = true;

    const startCamera = async () => {
      try {
        const mediaStream = await navigator.mediaDevices.getUserMedia({
          video: {
            facingMode: 'user',
            width: { ideal: 1280 },
            height: { ideal: 720 },
          },
        });

        if (mounted) {
          setStream(mediaStream);
          setPermissionGranted(true);
          setError(null);

          if (videoRef.current) {
            videoRef.current.srcObject = mediaStream;
          }
        }
      } catch (err) {
        if (mounted) {
          console.error('Camera error:', err);
          setError('Unable to access camera. Please check permissions.');
          setPermissionGranted(false);
        }
      }
    };

    startCamera();

    return () => {
      mounted = false;
      if (stream) {
        stream.getTracks().forEach(track => track.stop());
      }
    };
  }, []);

  const captureImage = useCallback(() => {
    if (!videoRef.current || !canvasRef.current) return;

    setIsCapturing(true);

    const video = videoRef.current;
    const canvas = canvasRef.current;
    const context = canvas.getContext('2d');

    if (context) {
      canvas.width = video.videoWidth;
      canvas.height = video.videoHeight;

      // Draw video frame to canvas
      context.drawImage(video, 0, 0, canvas.width, canvas.height);

      // Convert to data URL
      const imageData = canvas.toDataURL('image/jpeg', 0.8);

      // Stop camera
      if (stream) {
        stream.getTracks().forEach(track => track.stop());
      }

      onCapture(imageData);
    }

    setIsCapturing(false);
  }, [onCapture, stream]);

  if (error) {
    return (
      <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-sm">
        <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl">
          <div className="flex items-center gap-3 text-rose-600">
            <AlertCircle className="h-8 w-8" />
            <h3 className="text-xl font-bold">Camera Error</h3>
          </div>
          <p className="mt-2 text-slate-600">{error}</p>
          <button
            type="button"
            onClick={onCancel}
            className="mt-4 w-full rounded-xl bg-rose-600 py-3 font-semibold text-white hover:bg-rose-700"
          >
            Close
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="fixed inset-0 z-50 flex flex-col bg-black">
      {/* Header */}
      <div className="flex items-center justify-between px-6 py-4">
        <div className="flex items-center gap-3">
          <Camera className="h-6 w-6 text-cyan-400" />
          <h2 className="text-xl font-bold text-white">{label}</h2>
        </div>
        <button
          type="button"
          onClick={onCancel}
          className="rounded-full p-2 hover:bg-white/10"
        >
          <X className="h-6 w-6 text-white" />
        </button>
      </div>

      {/* Camera View */}
      <div className="relative flex-1 flex items-center justify-center bg-black">
        {!permissionGranted && (
          <div className="absolute inset-0 flex items-center justify-center">
            <div className="text-center">
              <Camera className="mx-auto h-16 w-16 text-slate-600" />
              <p className="mt-4 text-slate-400">Camera not available</p>
            </div>
          </div>
        )}

        <video
          ref={videoRef}
          autoPlay
          playsInline
          muted
          className="h-full max-h-[600px] w-auto rounded-lg object-cover shadow-2xl"
        />

        {/* Overlay UI */}
        <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
          <div className="relative h-64 w-48 rounded-2xl border-2 border-cyan-500/50 shadow-[0_0_0_9999px_rgba(0,0,0,0.7)]">
            <div className="absolute -top-3 left-1/2 -translate-x-1/2 bg-cyan-600 px-3 py-1 rounded-full text-xs font-semibold text-white">
              Frame Face Here
            </div>
            {/* Corner markers */}
            <div className="absolute top-0 left-0 h-4 w-4 border-t-2 border-l-2 border-cyan-500/50 rounded-tl-lg" />
            <div className="absolute top-0 right-0 h-4 w-4 border-t-2 border-r-2 border-cyan-500/50 rounded-tr-lg" />
            <div className="absolute bottom-0 left-0 h-4 w-4 border-b-2 border-l-2 border-cyan-500/50 rounded-bl-lg" />
            <div className="absolute bottom-0 right-0 h-4 w-4 border-b-2 border-r-2 border-cyan-500/50 rounded-br-lg" />
          </div>
        </div>

        {/* Canvas (hidden) */}
        <canvas ref={canvasRef} className="hidden" />
      </div>

      {/* Controls */}
      <div className="px-6 py-6">
        <div className="flex items-center justify-center gap-4">
          <button
            type="button"
            onClick={onCancel}
            className="rounded-xl px-6 py-3 font-semibold text-slate-300 hover:bg-white/10 hover:text-white"
          >
            Cancel
          </button>

          <button
            type="button"
            onClick={captureImage}
            disabled={isCapturing || !permissionGranted}
            className="group relative flex items-center gap-2 rounded-full bg-cyan-600 px-10 py-4 font-bold text-white shadow-lg shadow-cyan-600/30 transition-all hover:scale-105 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {isCapturing ? (
              <>
                <Loader2 className="h-6 w-6 animate-spin" />
                <span>Capturing...</span>
              </>
            ) : (
              <>
                <div className="h-12 w-12 rounded-full bg-white/20 transition-all group-hover:bg-white/30" />
                <span>Capture Photo</span>
              </>
            )}
          </button>
        </div>

        {/* Info */}
        <div className="mt-4 text-center">
          <p className="text-sm text-slate-400">
            {sectionId && <span>Section: <span className="text-cyan-400">{sectionId}</span> • </span>}
            {studentId && <span>Student: <span className="text-cyan-400">{studentId}</span> • </span>}
            <span className="text-amber-400">Ensure good lighting and clear face visibility</span>
          </p>
        </div>
      </div>
    </div>
  );
}
