import { useState } from 'react';
import { Camera, CheckCircle2, RefreshCw, ShieldCheck, Sparkles, X } from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';

interface FaceScanButtonProps {
  onSuccess?: (studentId: string) => void;
  className?: string;
}

export default function FaceScanButton({ onSuccess, className = '' }: FaceScanButtonProps) {
  const [isScanning, setIsScanning] = useState(false);
  const [scanStep, setScanStep] = useState<'idle' | 'capturing' | 'verifying' | 'success'>('idle');

  const startScan = () => {
    setIsScanning(true);
    setScanStep('capturing');

    // Simulate real-time face detection stages
    setTimeout(() => {
      setScanStep('verifying');
    }, 1800);

    setTimeout(() => {
      setScanStep('success');
    }, 3400);

    setTimeout(() => {
      setIsScanning(false);
      setScanStep('idle');
      if (onSuccess) {
        onSuccess('22CS1A0541');
      }
    }, 4500);
  };

  return (
    <>
      <button
        type="button"
        onClick={startScan}
        className={`relative group flex items-center justify-center gap-2.5 px-5 py-3 rounded-xl font-semibold text-sm transition-all duration-300 bg-gradient-to-r from-[#6C63FF]/20 via-[#00D4FF]/20 to-[#6C63FF]/20 text-[#00D4FF] border border-[#00D4FF]/40 hover:border-[#00D4FF] shadow-lg hover:shadow-[0_0_25px_rgba(0,212,255,0.4)] cursor-pointer ${className}`}
      >
        <span className="relative flex h-3 w-3">
          <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-[#00D4FF] opacity-75" />
          <span className="relative inline-flex rounded-full h-3 w-3 bg-[#00D4FF]" />
        </span>
        <Camera className="w-4 h-4 text-[#00D4FF] group-hover:scale-110 transition-transform" />
        <span className="tracking-wide">Scan Face to Login</span>
        <Sparkles className="w-3.5 h-3.5 text-[#6C63FF] ml-1" />
      </button>

      {/* Live Webcam & AI Face Recognition Scanner Modal */}
      <AnimatePresence>
        {isScanning && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="absolute inset-0 bg-[#0A0E1A]/90 backdrop-blur-2xl"
              onClick={() => setIsScanning(false)}
            />

            <motion.div
              initial={{ scale: 0.9, opacity: 0, y: 20 }}
              animate={{ scale: 1, opacity: 1, y: 0 }}
              exit={{ scale: 0.9, opacity: 0, y: 20 }}
              className="relative z-10 w-full max-w-md bg-[#0A0E1A] border border-[#6C63FF]/40 rounded-3xl p-6 shadow-[0_0_50px_rgba(108,99,255,0.3)] text-center flex flex-col items-center"
            >
              <button
                type="button"
                onClick={() => setIsScanning(false)}
                className="absolute top-4 right-4 text-slate-400 hover:text-white p-1 rounded-lg cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>

              <div className="flex items-center gap-2 mb-4 text-[#00D4FF] text-xs font-semibold uppercase tracking-widest font-mono">
                <ShieldCheck className="w-4 h-4" />
                <span>AI Face Scanner • AdaFace Deep Embeddings</span>
              </div>

              {/* Simulated Camera Feed Container */}
              <div className="relative w-64 h-64 rounded-2xl overflow-hidden bg-slate-900 border-2 border-[#00D4FF]/30 flex items-center justify-center shadow-inner my-2">
                {/* Simulated webcam video background */}
                <div className="absolute inset-0 bg-gradient-to-tr from-slate-950 via-slate-900 to-indigo-950 flex items-center justify-center">
                  <div className="w-32 h-32 rounded-full border-2 border-dashed border-[#00D4FF]/40 animate-spin-slow flex items-center justify-center">
                    <div className="w-24 h-24 rounded-full bg-[#6C63FF]/20 backdrop-blur-md" />
                  </div>
                </div>

                {/* Face Bounding Box SVG Frame */}
                <svg className="absolute inset-0 w-full h-full p-4 pointer-events-none" viewBox="0 0 100 100">
                  <path d="M 10 30 L 10 10 L 30 10" fill="none" stroke="#00D4FF" strokeWidth="2" strokeLinecap="round" />
                  <path d="M 70 10 L 90 10 L 90 30" fill="none" stroke="#00D4FF" strokeWidth="2" strokeLinecap="round" />
                  <path d="M 90 70 L 90 90 L 70 90" fill="none" stroke="#00D4FF" strokeWidth="2" strokeLinecap="round" />
                  <path d="M 30 90 L 10 90 L 10 70" fill="none" stroke="#00D4FF" strokeWidth="2" strokeLinecap="round" />
                </svg>

                {/* Laser Scanning Beam */}
                {scanStep !== 'success' && (
                  <motion.div
                    animate={{ y: [-100, 100, -100] }}
                    transition={{ duration: 1.5, repeat: Infinity, ease: 'linear' }}
                    className="absolute w-full h-1 bg-gradient-to-r from-transparent via-[#00D4FF] to-transparent shadow-[0_0_15px_#00D4FF]"
                  />
                )}

                {/* Status Overlay */}
                {scanStep === 'success' && (
                  <motion.div
                    initial={{ scale: 0.5, opacity: 0 }}
                    animate={{ scale: 1, opacity: 1 }}
                    className="absolute inset-0 bg-[#00E896]/20 backdrop-blur-sm flex flex-col items-center justify-center text-[#00E896]"
                  >
                    <CheckCircle2 className="size-icon-state mb-2 drop-shadow-[0_0_15px_#00E896]" />
                    <span className="font-bold text-sm tracking-wide text-white">Identity Verified</span>
                    <span className="text-xs text-[#00E896] font-mono mt-1">Balaji R (99.8% Match)</span>
                  </motion.div>
                )}
              </div>

              {/* Status Message Footer */}
              <div className="mt-4 space-y-1">
                {scanStep === 'capturing' && (
                  <p className="text-sm text-cyan-300 font-medium flex items-center justify-center gap-2">
                    <RefreshCw className="w-4 h-4 animate-spin text-[#00D4FF]" />
                    Detecting face alignment... Position in center
                  </p>
                )}
                {scanStep === 'verifying' && (
                  <p className="text-sm text-violet-300 font-medium flex items-center justify-center gap-2">
                    <Sparkles className="w-4 h-4 animate-pulse text-[#6C63FF]" />
                    Matching 512-D vector against FAISS index...
                  </p>
                )}
                {scanStep === 'success' && (
                  <p className="text-sm text-[#00E896] font-semibold">
                    Welcome back, Balaji! Logging you in...
                  </p>
                )}
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>
    </>
  );
}
